"""Copy an accepted film into the chosen delivery folder and retain earlier editions."""

import argparse
from itertools import count
import os
from pathlib import Path
import shutil
import tempfile

from film_io import MOTION_FRAMES, check_video, file_digest


def publish(video, destination):
    video = video.resolve(strict=True)
    if video.suffix.lower() != '.mp4':
        raise ValueError('请选择已通过画面复查的 MP4。')
    stream = check_video(video, MOTION_FRAMES, audio=False)
    if stream['codec_name'] != 'h264':
        raise ValueError('交付成片须使用 H.264。')
    destination.mkdir(parents=True, exist_ok=True)
    digest = file_digest(video)
    with tempfile.NamedTemporaryFile(dir=destination, prefix='.reveal-', suffix='.part', delete=False) as staged:
        temp = Path(staged.name)
    try:
        shutil.copyfile(video, temp)
        if file_digest(temp) != digest:
            raise OSError('复制后的成片校验失败。')
        for n in count(1):
            candidate = destination / (video.name if n == 1 else f'{video.stem}（{n}）{video.suffix}')
            try:
                if os.name == 'nt':
                    temp.rename(candidate)  # Windows refuses to replace an existing file.
                else:
                    os.link(temp, candidate)
                return candidate
            except FileExistsError:
                if candidate.is_file() and file_digest(candidate) == digest:
                    return candidate
    finally:
        temp.unlink(missing_ok=True)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('video', type=Path, help='已验收的成片 MP4')
    cli.add_argument('--dest', type=Path, required=True, help='用户指定或该期既有的成片目录')
    args = cli.parse_args()
    print(publish(args.video, args.dest).resolve())
