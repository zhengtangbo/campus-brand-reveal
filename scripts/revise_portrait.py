"""Revise the portrait in a template draft and deliver its moving, silent 92-frame edition."""

import argparse
from contextlib import contextmanager, ExitStack
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import cv2
import numpy as np
from PIL import Image

from draft_registration import available_folder, finalize_draft, register
from film_io import FPS, HEIGHT, MOTION_FRAMES, WIDTH, check_video, file_digest, load_json, micros, run_ffmpeg, write_json
from render_layers import encoder, premultiplied
from visual_parts import SIZE, ease, portrait_cutout, stamp

FILES = ('background.png', 'campus.mov', 'light.mov', 'emblem.mov', 'portrait.mov', 'subjects.mov', 'typography.mov')
PORTRAIT = 'portrait.mov'
# The previous 137-frame edition faded into its hold starting at zero-based frame 83.
LEGACY_FRAMES, LEGACY_DISSOLVE = 137, 83
FACE_ROI = np.s_[280:HEIGHT, :816]
IDENTITY = {'alpha': 1., 'rotation': 0., 'scale': {'x': 1., 'y': 1.},
            'transform': {'x': 0., 'y': 0.}, 'flip': {'horizontal': False, 'vertical': False}}
FULL_CROP = {f'{corner}_{axis}': amount for corner, x, y in (
    ('upper_left', 0, 0), ('upper_right', 1, 0), ('lower_left', 0, 1), ('lower_right', 1, 1)
) for axis, amount in (('x', x), ('y', y))}


def read_timeline(folder):
    for filename in ('draft_info.json', 'draft_content.json'):
        try:
            data = load_json(folder / filename)
        except (FileNotFoundError, ValueError):
            continue
        if isinstance(data, dict) and 'tracks' in data and 'materials' in data:
            return data
    raise ValueError('需要可读的同版分层草稿。请提供带 materials 的本地未加密副本。')


def extract_visuals(timeline, folder):
    """Retain the original seven tracks with their names and template timing."""
    duration = timeline['duration']
    frames = round(duration * FPS / 1_000_000)
    canvas = timeline['canvas_config']
    if (canvas['width'], canvas['height'], timeline['fps']) != (WIDTH, HEIGHT, FPS) or frames not in (MOTION_FRAMES, LEGACY_FRAMES):
        raise ValueError('草稿须为本系列的 1080p、30fps 动画或旧版 137 帧实况稿。')
    materials = timeline['materials']
    videos = {v['id']: v for v in materials['videos']}
    speeds = {s['id'] for s in materials.get('speeds', []) if s.get('speed') == 1 and s.get('curve_speed') is None and not s.get('mode', 0)}
    tracks = [t for t in timeline['tracks'] if t['type'] != 'audio']
    if any(t['type'] != 'video' or len(t['segments']) != 1 for t in tracks):
        raise ValueError('有额外轨道或分段剪辑，请从草稿副本保留用户的编辑并在剪映替换人物。')
    tracks.sort(key=lambda t: t['segments'][0]['render_index'])
    files = [Path(videos[t['segments'][0]['material_id']]['path']).name for t in tracks]
    expected = list(FILES) + (['freeze.png'] if frames == LEGACY_FRAMES else [])
    if files != expected:
        raise ValueError('草稿视觉轨与同款七层结构不匹配。请在剪映的草稿副本上修订。')
    tracks = tracks[:len(FILES)]
    required = set()
    for index, (filename, track) in enumerate(zip(FILES, tracks)):
        segment, = track['segments']
        material = videos[segment['material_id']]
        refs = set(segment.get('extra_material_refs', []))
        expected_duration = micros(MOTION_FRAMES)
        def full(interval):
            return abs(interval['start']) <= 1 and abs(interval['duration'] - expected_duration) <= 1
        if (track.get('attribute', 0) or segment['render_index'] != index or not segment.get('visible', True)
                or segment.get('speed', 1) != 1 or segment.get('reverse') or segment.get('clip') != IDENTITY
                or segment.get('common_keyframes') or segment.get('keyframe_refs') or not refs <= speeds
                or not full(segment['source_timerange']) or not full(segment['target_timerange'])
                or material.get('crop', FULL_CROP) != FULL_CROP or material.get('crop_scale', 1) != 1
                or any(segment.get(k) for k in ('enable_color_correct_adjust','enable_color_match_adjust','enable_smart_color_adjust'))):
            raise ValueError(f'{filename} 含自定义剪辑。请在剪映副本中保留原编辑、替换肖像。')
        path = folder / 'materials' / filename
        if filename.endswith('.mov'):
            check_video(path, MOTION_FRAMES, alpha=True, audio=False)
        elif not path.is_file():
            raise FileNotFoundError(path)
        segment['volume'] = 0
        required.update([segment['material_id'], *refs])
    for kind, entries in materials.items():
        if isinstance(entries, list):
            materials[kind] = [v for v in entries if isinstance(v, dict) and v.get('id') in required]
    timeline.update(duration=micros(MOTION_FRAMES), tracks=tracks)
    return frames


@contextmanager
def managed(pipe):
    try:
        yield pipe
        if pipe.stdin:
            pipe.stdin.close()
        if pipe.stdout:
            pipe.stdout.close()
        if pipe.wait():
            raise RuntimeError('FFmpeg 未完成编解码，请核查分层素材。')
    finally:
        if pipe.poll() is None:
            pipe.kill()
            pipe.wait()


def decoder(path, start, end, fmt, log, crop=False):
    filters = [f'trim=start_frame={start}:end_frame={end}']
    if crop:
        filters.append('crop=816:800:0:280')
    return subprocess.Popen(['ffmpeg','-nostdin','-v','error','-threads','2','-filter_threads','1','-i',str(path),
                             '-an','-vf',','.join(filters),'-threads','1','-f','rawvideo','-pix_fmt',fmt,'-'],
                            stdout=subprocess.PIPE, stderr=log)


def layer_decoder(materials, start, end, cropped, log):
    # Decode all layers in one FFmpeg process, in scanline order from background to text.
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-filter_complex_threads', '1']
    graph = []
    inputs = []
    for i, name in enumerate(FILES[1:]):
        cmd.extend(['-threads', '1', '-i', str(materials/name)])
        filters = [f'trim=start_frame={start}:end_frame={end}']
        if cropped:
            filters.append('crop=816:800:0:280')
        filters.append('format=rgba')
        inputs.append(f'[rgba{i}]')
        graph.append(f'[{i}:v]' + ','.join(filters) + inputs[-1])
    graph.append(''.join(inputs) + f'vstack=inputs={len(inputs)}[packed]')
    cmd.extend(['-filter_complex', ';'.join(graph), '-map', '[packed]', '-an', '-threads', '1',
                '-f', 'rawvideo', '-pix_fmt', 'rgba', '-'])
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=log)


def read_frame(pipe, shape):
    raw = pipe.stdout.read(int(np.prod(shape)))
    if len(raw) != int(np.prod(shape)):
        raise RuntimeError('源片或分层素材提前结束。')
    return np.frombuffer(raw, np.uint8).reshape(shape)


def composite(background, layers, cutout=None):
    image = background.copy()
    for filename, pixels in layers.items():
        if filename == PORTRAIT and cutout is not None:
            pixels = cutout
        alpha = cv2.cvtColor(pixels[..., 3], cv2.COLOR_GRAY2RGB)
        color = pixels[..., :3]
        # ProRes tracks contain associated RGB; the freshly generated PIL portrait is straight.
        if filename == PORTRAIT and cutout is not None:
            color = cv2.multiply(color, alpha, scale=1/255.)
        image = cv2.add(cv2.multiply(image, 255 - alpha, scale=1/255.), color)
    return image


def render(original, materials, portrait_path, frames, output):
    subject = portrait_cutout(portrait_path)
    with Image.open(materials / FILES[0]) as im:
        if im.size != SIZE:
            raise ValueError('背景文件与 1080p 画布尺寸不同。')
        background = np.asarray(im.convert('RGB'))
    portrait = output / PORTRAIT
    movie = output / 'picture.mp4'
    spans = [(0, MOTION_FRAMES, True)] if frames == MOTION_FRAMES else [(0, LEGACY_DISSOLVE, True),(LEGACY_DISSOLVE, MOTION_FRAMES, False)]
    feather = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13))
    cv2.setNumThreads(1)
    with (output / 'encoding.log').open('w+b') as log, ExitStack() as encoders:
        face_stream = encoders.enter_context(managed(encoder(portrait, MOTION_FRAMES, False, log)))
        final_stream = encoders.enter_context(managed(encoder(movie, MOTION_FRAMES, True, log)))
        for start, end, patch_source in spans:
            with ExitStack() as readers:
                layers = readers.enter_context(managed(layer_decoder(materials, start, end, patch_source, log)))
                if patch_source:
                    source = readers.enter_context(managed(decoder(original, start, end, 'rgb24', log)))
                bg = background[FACE_ROI] if patch_source else background
                shape = (*bg.shape[:2], 4)
                for i in range(start, end):
                    rgba = read_frame(layers, (len(FILES)-1, *shape))
                    parts = dict(zip(FILES[1:], rgba))
                    canvas = Image.new('RGBA', SIZE)
                    opacity = ease(i/FPS, .558, .895)
                    stamp(canvas, subject, opacity, -53*(1-opacity), 14*(1-opacity))
                    face_stream.stdin.write(premultiplied(canvas))
                    cutout = np.asarray(canvas)
                    if patch_source:
                        old = read_frame(source, (HEIGHT, WIDTH, 3))
                        old_roi = old[FACE_ROI]
                        cutout = cutout[FACE_ROI]
                        if i in (31, 62):
                            sample = composite(bg, parts)
                            reduce = lambda a: cv2.resize(a, (204, 200), interpolation=cv2.INTER_AREA).astype(np.float32)
                            if np.abs(reduce(sample) - reduce(old_roi)).mean() > 7:
                                raise ValueError('原成片与草稿的实际展开画面不匹配。请选同一版来源。')
                        mask = (np.maximum(parts[PORTRAIT][..., 3], cutout[..., 3]) > 3).astype(np.float32)
                        mask = cv2.GaussianBlur(cv2.dilate(mask, feather), (0, 0), 2)[..., None]
                        result = old.copy()
                        result[FACE_ROI] = np.rint(old_roi*(1-mask) + composite(bg, parts, cutout)*mask).astype(np.uint8)
                    else:
                        # Remove the old crossfade by rebuilding these nine complete frames from their moving layers.
                        result = composite(bg, parts, cutout)
                    final_stream.stdin.write(result.tobytes())
    return movie, portrait


def revise(args):
    cfg = load_json(args.config)
    name = cfg['name']
    original, old, new = [p.resolve(strict=True) for p in (args.draft, args.video, args.portrait)]
    timeline = read_timeline(original)
    if not name or timeline.get('name', '').split('·', 1)[0] != name:
        raise ValueError('草稿名称与配置中的学校/公司名称不同，请核对版本。')
    frames = extract_visuals(timeline, original)
    info = check_video(old, frames)
    if info['codec_name'] != 'h264':
        raise ValueError('请输入同版已导出的 H.264 成片。')
    with Image.open(new) as im:
        low, high = im.convert('RGBA').getchannel('A').getextrema()
        if im.format != 'PNG' or low > 10 or high < 128:
            raise ValueError('请提供人物清楚且有真实透明背景的 PNG。')
    parent = args.out.resolve()
    if parent.is_relative_to(original):
        raise ValueError('修订输出须位于原稿目录之外。')
    parent.mkdir(parents=True, exist_ok=True)
    title = name + '·肖像精修'
    target = available_folder(parent, title)
    final_draft = target / 'draft' / target.name
    final_video = target / (target.name + '.mp4')
    with tempfile.TemporaryDirectory(prefix='.portrait-', dir=parent) as td:
        temporary = Path(td)
        clip, new_track = render(old, original/'materials', new, frames, temporary)
        out = temporary / 'revision'
        draft = out / 'draft' / final_draft.name
        local = draft / 'materials'
        local.mkdir(parents=True)
        for filename in FILES:
            source = new_track if filename == PORTRAIT else original / 'materials' / filename
            shutil.copyfile(source, local / filename)
            if file_digest(source) != file_digest(local / filename):
                raise RuntimeError(f'修订草稿媒体复制错误：{filename}')
        for filename in ('draft_meta_info.json', 'draft_settings', 'key_value.json'):
            src = original / filename
            if src.is_file():
                shutil.copyfile(src, draft / filename)
        write_json(draft / 'draft_info.json', timeline)
        video = out / final_video.name
        run_ffmpeg('-i', clip, '-i', old, '-map', '0:v:0', '-map_metadata', '1', '-metadata', 'title='+target.name,
                   '-an', '-c:v', 'copy', '-movie_timescale', '30000', '-movflags', '+faststart', video)
        check_video(video, MOTION_FRAMES, audio=False)
        check_video(local/PORTRAIT, MOTION_FRAMES, alpha=True, audio=False)
        run_ffmpeg('-i', video, '-vf', r'select=eq(n\,62),scale=640:-2', '-frames:v','1','-q:v','2','-update','1',draft/'draft_cover.jpg')
        finalize_draft(draft, final_draft)
        if os.path.lexists(target):
            raise FileExistsError('另一进程刚创建了同名修订版，请再运行一次。')
        out.rename(target)
    installed = None
    if args.register:
        root = args.draft_root
        if root is None:
            from make_draft import editor_scripts
            sys.path.insert(0, str(editor_scripts(None)))
            from jy_wrapper import get_default_drafts_root
            root = Path(get_default_drafts_root())
        installed = register(final_draft, root, final_draft.name)
    print(json.dumps({'video':str(final_video),'staged_draft':str(final_draft),'registered_draft':str(installed) if installed else None,
                      'frames':MOTION_FRAMES,'fps':FPS,'audio_tracks':0},ensure_ascii=False))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--draft',required=True,type=Path,help='同版可读分层剪映草稿')
    cli.add_argument('--video',required=True,type=Path,help='同版学校或公司成片 MP4')
    cli.add_argument('--portrait',required=True,type=Path,help='本人的新透明肖像 PNG')
    cli.add_argument('--config',required=True,type=Path,help='原 school.json 或 company.json')
    cli.add_argument('--out',required=True,type=Path,help='版本输出目录')
    cli.add_argument('--register',action='store_true',help='加入剪映本地草稿库')
    cli.add_argument('--draft-root',type=Path,help='配合 --register 指定草稿库')
    try:
        revise(cli.parse_args())
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        cli.exit(1, f'{error}\n')
