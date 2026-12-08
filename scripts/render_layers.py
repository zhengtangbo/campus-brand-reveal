"""Render a school's silent reveal and the seven registered Jianying layers."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

import cv2
import numpy as np
from PIL import Image

from film_io import TRACKS, check_video
from prepare_school import local_file
from visual_parts import (
    FPS, FRAMES, H, SIZE, W, badge_frame, badge_slices, campus_frame, ease,
    font_paths, mark_origin_inset, plaque_sprite, portrait_cutout, read_emblem, stamp, subject_frame,
    subject_icon, text_sprites, textured_red, type_frame,
)
from visual_scene import SceneLight, grade_campus


SETTLED = 33  # Frame 32 is fully settled.
OVERLAYS = [Path(filename).stem for filename, _ in TRACKS[1:]]


def premultiplied(image):
    """Jianying imports these ProRes clips as associated (premultiplied) RGBA."""
    pixels = np.array(image)
    alpha = pixels[..., 3:].astype(np.uint16)
    pixels[..., :3] = (pixels[..., :3].astype(np.uint16)*alpha+127)//255
    return pixels.tobytes()


def encoder(path, input_frames, motion, log):
    options = [
        'ffmpeg','-nostdin','-hide_banner','-v','error','-y','-filter_threads','1',
        '-threads','1','-f','rawvideo','-pix_fmt','rgb24' if motion else 'rgba',
        '-video_size',f'{W}x{H}','-framerate',str(FPS),'-i','pipe:0','-an',
    ]
    filters = ['scale=out_color_matrix=bt709:out_range=tv']
    if input_frames < FRAMES:
        filters.append(f'tpad=stop_mode=clone:stop={FRAMES-input_frames}')
    options.extend(['-vf',','.join(filters),'-color_primaries','bt709','-colorspace','bt709',
                    '-color_trc','bt709','-color_range','tv','-threads','2'])
    if motion:
        options.extend(['-c:v','libx264','-preset','fast','-crf','16','-pix_fmt','yuv420p',
                        '-movflags','+faststart'])
    else:
        options.extend(['-c:v','prores_ks','-profile:v','4','-pix_fmt','yuva444p10le',
                        '-alpha_bits','16','-qscale:v','9','-vendor','apl0'])
    return subprocess.Popen([*options,str(path)],stdin=subprocess.PIPE,stderr=log)


def draw(config, staging):
    with config.open(encoding='utf-8-sig') as f:
        school = json.load(f)
    folder = config.resolve().parent
    def resolve(value):
        return local_file(folder, value)
    subjects = school['subjects']
    if len(subjects) != 2:
        raise ValueError('Exactly two subjects and two corresponding icon files are required.')
    emblem = read_emblem(resolve(school['emblem']))
    origin_inset = mark_origin_inset(emblem)
    tex,lit = grade_campus(resolve(school['campus']['image']),school['campus'],origin_inset)
    light = SceneLight(lit,origin_inset)
    slices = badge_slices(emblem)
    portrait = portrait_cutout(resolve(school['person']['image']))
    symbols = [
        subject_icon(resolve(subjects[0]['icon']), (1343,126), (192,167)),
        subject_icon(resolve(subjects[1]['icon']), (1634,269), (207,130)),
    ]
    plaque = plaque_sprite()
    labels = text_sprites(school,font_paths(school.get('fonts',{}),resolve),origin_inset)
    background = textured_red()
    background.convert('RGB').save(staging/'background.png')

    processes = {}
    with (staging/'encoding.log').open('w+b') as log:
        try:
            for key in OVERLAYS:
                inputs = FRAMES if key=='light' else SETTLED
                processes[key] = encoder(staging/(key+'.mov'),inputs,False,log)
            processes['motion'] = encoder(staging/'motion.mp4',FRAMES,True,log)
            for i in range(FRAMES):
                t = i/FPS
                if i < SETTLED:
                    face = Image.new('RGBA', SIZE)
                    p = ease(t,.558,.895)
                    stamp(face,portrait,p,-53*(1-p),14*(1-p))
                    parts = {
                        'campus': campus_frame(tex,t,origin_inset), 'emblem': badge_frame(emblem,slices,t),
                        'portrait': face, 'subjects': subject_frame(*symbols,plaque,t),
                        'typography': type_frame(labels,t),
                    }
                    top = parts['emblem'].copy()
                    for layer in ('portrait','subjects','typography'):
                        top.alpha_composite(parts[layer])
                    base = Image.alpha_composite(background,parts['campus'])
                    for key, part in parts.items():
                        processes[key].stdin.write(premultiplied(part))
                scanned = light.frame(t)
                processes['light'].stdin.write(premultiplied(scanned))
                frame = Image.alpha_composite(base,scanned)
                frame.alpha_composite(top)
                processes['motion'].stdin.write(frame.convert('RGB').tobytes())
            for proc in processes.values():
                proc.stdin.close()
            failures = [key for key,proc in processes.items() if proc.wait()]
            if failures:
                raise RuntimeError(f'FFmpeg encoder failure for {failures}')
        except BaseException as err:
            for proc in processes.values():
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
            log.seek(0)
            info = log.read().decode('utf-8',errors='replace').strip()
            if info:
                raise RuntimeError(info) from err
            raise


def render(config, output):
    cv2.setNumThreads(2)
    output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.render-',dir=output) as tmp:
        staging = Path(tmp)
        draw(config,staging)
        for key in OVERLAYS:
            check_video(staging/(key+'.mov'),FRAMES,alpha=True,audio=False)
        check_video(staging/'motion.mp4',FRAMES,audio=False)
        for name in [x[0] for x in TRACKS]+['motion.mp4']:
            os.replace(staging/name,output/name)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--config',type=Path,required=True,help='School-specific school.json')
    cli.add_argument('--out',type=Path,required=True,help='Output layer directory')
    args = cli.parse_args()
    render(args.config,args.out)
    print(args.out.resolve())
