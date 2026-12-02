"""Compare the source, transparent artwork on the episode color, and a full-information motion frame."""

import argparse
import io
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from film_io import MOTION_FRAMES
from visual_parts import system_fonts


def review(portrait, video, target, source=None):
    with Image.open(portrait) as opened:
        art = opened.convert('RGBA')
    alpha = art.getchannel('A')
    least_alpha, most_alpha = alpha.getextrema()
    if least_alpha > 10 or most_alpha < 128:
        raise ValueError('肖像 PNG 需要可见人物及真实的透明背景。')
    art = art.crop(alpha.getbbox())
    frame_filter = f'select=eq(n\\,{MOTION_FRAMES-1})'
    frame = subprocess.check_output([
        'ffmpeg', '-v', 'error', '-i', str(video), '-vf', frame_filter,
        '-frames:v', '1', '-c:v', 'png', '-f', 'image2pipe', '-',
    ])
    with Image.open(io.BytesIO(frame)) as decoded:
        full = decoded.convert('RGB')
    ground = Image.new('RGBA', art.size, full.getpixel((12, 260)))
    ground.alpha_composite(art)
    panels = []
    if source:
        with Image.open(source) as opened:
            panels.append(('本人原图', ImageOps.exif_transpose(opened).convert('RGB')))
    panels += [('透明肖像 · 本片底色', ground.convert('RGB')),
               ('导出成片 · 末帧局部', full.crop((8, 280, 808, 1080)))]
    panel_w, panel_h = 460, 466
    board = Image.new('RGB', (len(panels) * panel_w, panel_h + 54), '#282321')
    draw = ImageDraw.Draw(board)
    font_file = next((p for p in system_fonts()['sans'] if p.is_file()), None)
    font = ImageFont.truetype(str(font_file), 22) if font_file else ImageFont.load_default()
    labels = ['Source photograph', 'Artwork on episode color', 'Last motion frame'][-len(panels):]
    for i, (label, picture) in enumerate(panels):
        picture = ImageOps.contain(picture, (panel_w - 16, panel_h), Image.Resampling.LANCZOS)
        left = i * panel_w
        board.paste(picture, (left + (panel_w-picture.width)//2, (panel_h-picture.height)//2))
        draw.text((left+12, panel_h+10), label if font_file else labels[i],
                  font=font, fill='#f6e9d4')
    target.parent.mkdir(parents=True, exist_ok=True)
    board.save(target, 'JPEG', quality=94)
    return target


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--portrait', required=True, type=Path)
    cli.add_argument('--video', required=True, type=Path)
    cli.add_argument('--out', required=True, type=Path, help='输出检查图 JPG')
    cli.add_argument('--source', type=Path, help='本人的已核实原图')
    args = cli.parse_args()
    print(review(args.portrait, args.video, args.out, args.source))
