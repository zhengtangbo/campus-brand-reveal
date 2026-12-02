"""Check the silent master, continued sweep motion and comparison with the approved clip."""
import argparse
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from film_io import FPS, MOTION_FRAMES, SKILL, check_video, write_json


WIDTH, HEIGHT = 384, 216


def frames(path, *, reference=False):
    filters = f'scale={WIDTH}:{HEIGHT}'
    if reference:
        filters = (f'fps={FPS},scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,'
                   f'pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2')
    limit = ['-frames:v', str(MOTION_FRAMES)] if reference else []
    data = subprocess.check_output([
        'ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-i', str(path), '-map', '0:v:0',
        '-vf', filters, *limit, '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'])
    return np.frombuffer(data, np.uint8).reshape(-1, HEIGHT, WIDTH, 3)


def contact_sheet(reference, output, folder):
    indices = [5, 19, 31, 47, 62, 84, 91]
    columns = [('EXPORT', output)]
    if reference is not None:
        columns.insert(0, ('REFERENCE', reference))
    board = Image.new('RGB', (len(columns) * WIDTH, len(indices) * (HEIGHT + 24)), '#181818')
    pen = ImageDraw.Draw(board)
    for row, index in enumerate(indices):
        y = row * (HEIGHT + 24)
        for column, (label, clip) in enumerate(columns):
            x = column * WIDTH
            if index < len(clip):
                pen.text((x+8, y+5), f'{label}   {index/FPS:.3f} s', fill='#fff5e8')
                board.paste(Image.fromarray(clip[index]), (x, y+24))
    board.save(folder / 'comparison.jpg', quality=93)


def verify(video, motion, out, kind, reference=None):
    out.mkdir(parents=True, exist_ok=True)
    stream = check_video(video, MOTION_FRAMES, audio=False)
    if stream['codec_name'] != 'h264' or abs(float(stream['duration']) - MOTION_FRAMES/FPS) > 0.0001:
        raise ValueError('成片须为约 3.07 秒的 H.264。')
    check_video(motion, MOTION_FRAMES, audio=False)
    master, source = frames(video), frames(motion)
    if len(master) != MOTION_FRAMES or not np.array_equal(master, source):
        raise ValueError('导出帧与连续动态源片不一致。')
    field = master[83:, 90:204, 148:233].astype(np.int16)
    sweep_diffs = np.abs(np.diff(field, axis=0)).mean(axis=(1,2,3))
    if reference is None:
        demo = SKILL / 'examples' / f'{kind}-reference.mp4'
        reference = demo if demo.is_file() else None
    ref_frames = frames(reference, reference=True) if reference is not None else None
    contact_sheet(ref_frames, master, out)
    report = {'frames': len(master), 'fps': FPS, 'audio_streams': 0,
              'duration_seconds': float(stream['duration']), 'sweep_mae_final_8': sweep_diffs.tolist()}
    write_json(out / 'review.json', report)
    if np.min(sweep_diffs) < 0.25:
        raise ValueError('最后八帧中存在停住或几乎不可见的扫光，请检查实际打开的中央场景。')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--video', type=Path, required=True)
    parser.add_argument('--motion', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--kind', choices=['school','company'], default='school')
    parser.add_argument('--reference', type=Path, help='与本次成片按时间对照的本地参考视频')
    args = parser.parse_args()
    verify(args.video, args.motion, args.out, args.kind, args.reference)
