"""Shared drawing primitives and editorial timing for the red campus reveal."""
import math
import os
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

W, H, FPS, FRAMES = 1920, 1080, 30, 92
SIZE = (W, H)
CX = W // 2
Y, X = np.ogrid[:H, :W]
IVORY = (252, 237, 213)
INK = (40, 14, 12)
RESAMPLE = Image.Resampling.LANCZOS
TRANSPARENT = Image.new("RGBA", SIZE)


def clamp(value):
    return min(1.0, max(0.0, value))


def ease(t, start, end):
    u = clamp((t - start) / (end - start))
    return u * u * (3 - 2 * u)


def stamp(canvas, sprite, alpha=1.0, dx=0, dy=0):
    if alpha <= 0:
        return
    graphic, (x, y) = sprite
    if alpha < 1:
        graphic = graphic.copy()
        graphic.putalpha(graphic.getchannel('A').point(lambda a: round(a * alpha)))
    canvas.alpha_composite(graphic, (round(x + dx), round(y + dy)))


def textured_red():
    rng = np.random.default_rng(4107)
    low = cv2.resize(rng.normal(0, 1, (22, 40)).astype(np.float32), SIZE, interpolation=cv2.INTER_CUBIC)
    fine = rng.normal(0, 0.79, (H, W)).astype(np.float32)
    radial = np.exp(-((X - 900) ** 2 / 1.55e6 + (Y - 510) ** 2 / 7.0e5))
    bands = 0.55 * np.sin((X * 0.35 + Y * 1.20) / 48.0)
    signal = 15 * radial + 1.15 * low + fine + bands - 0.0038 * X
    rgb = np.stack((129 + 1.58 * signal, 19 + 0.80 * signal, 17 + 0.64 * signal), 2)
    return Image.fromarray(np.uint8(np.clip(rgb, 0, 255))).convert('RGBA')


def ease_grid(x, start, end):
    u = np.clip((x - start) / (end - start), 0, 1)
    return u * u * (3 - 2 * u)


def campus_frame(texture, age):
    rise = ease(age, .34, .79)
    spread = ease(age, .395, .84)
    if spread <= 0:
        return TRANSPARENT
    center_y = 540 - 310 * rise
    length = max(1, H - center_y)
    width = (13 + 1080 * spread) * ease(age, .395, .49)
    offset = np.abs(X - CX) - np.maximum(0, Y - center_y) * width / length
    dist = offset / math.hypot(1, width / length)
    visible = (Y >= center_y) * ease(age, .395, .49)
    coverage = np.clip(0.8 - dist / 1.5, 0, 1) * visible
    outer = (0.57 * np.exp(-0.5 * (dist / 6.2) ** 2) + 0.15 * np.exp(-0.5 * (dist / 13.6) ** 2)) * visible
    scarlet = np.clip(1.6 - np.abs(dist) / 2.5, 0, 1) * visible
    core = np.clip(1.3 - np.abs(dist + 0.90) / 0.95, 0, 1) * visible
    inner_shadow = (1 - 0.40 * np.exp(-0.5 * ((dist + 12) / 7) ** 2)).astype(np.float32)
    rgba = np.empty((H, W, 4), dtype=np.uint8)
    rgba[..., :3] = np.uint8(texture * inner_shadow[..., None])
    rgba[..., 3] = np.uint8(coverage * 255)
    result = Image.fromarray(rgba.copy())
    rgba[..., :3] = (175, 15, 7)
    rgba[..., 3] = np.uint8(np.clip(outer, 0, 1) * 255)
    result = Image.alpha_composite(Image.fromarray(rgba.copy()), result)
    rgba[..., :3] = (255, 67, 47)
    rgba[..., 3] = np.uint8(scarlet * 228)
    result = Image.alpha_composite(result, Image.fromarray(rgba.copy()))
    rgba[..., :3] = (255, 228, 187)
    rgba[..., 3] = np.uint8(core * 249)
    return Image.alpha_composite(result, Image.fromarray(rgba))


def badge_slices(badge):
    coords = np.arange(badge.width) - badge.width / 2
    ang = np.mod(np.arctan2(coords[:, None], coords[None, :]) + math.tau, math.tau)
    alpha = np.asarray(badge.getchannel('A'))
    pieces = []
    for i in range(6):
        angle = i * math.tau / 6 - math.pi / 9
        half_wedge = math.pi / 6
        distance = np.abs((ang - angle + math.pi) % math.tau - math.pi)
        mask = np.uint8(alpha * np.clip((half_wedge - distance) * 150 + 0.70, 0, 1))
        piece = badge.copy()
        piece.putalpha(Image.fromarray(mask))
        pieces.append((angle, piece))
    return pieces


def badge_frame(badge, pieces, t):
    result = Image.new('RGBA', SIZE)
    rise = ease(t, .34, .79)
    center_y = 540 - 310 * rise
    half = badge.width // 2
    if t >= .275:
        stamp(result, (badge, (CX - half, center_y - half)))
        return result
    for i, (angle, piece) in enumerate(pieces):
        show = ease(t, .042 + (i % 3) * .011, .113 + i * .011)
        join = ease(t, .077 + i * .008, .246 + i * .005)
        slide = 77 * (1 - join)
        loc = CX - half + math.cos(angle) * slide, center_y - half + math.sin(angle) * slide
        rotated = piece.rotate((i % 3 - 1) * (1 - join) * 17, resample=Image.Resampling.BICUBIC)
        stamp(result, (rotated, loc), show)
    if t > .210:
        stamp(result, (badge, (CX - half, center_y - half)), ease(t, .210, .275))
    return result


def plaque_sprite():
    w, h = 712, 163
    y, x = np.ogrid[:h, :w]
    alpha = (225 * (1 - ease_grid(x, 380, w - 2)) * (1 - 0.12 * ease_grid(y, 112, 161))).astype(np.uint8)
    rgba = np.empty((h, w, 4), dtype=np.uint8)
    shade = (np.sin((x + .75 * y) / 8) * 1.6 + np.sin((x + .75 * y) / 83) * 3.2)
    rgba[..., 0] = 52 + shade
    rgba[..., 1] = 15 + shade
    rgba[..., 2] = 13 + shade
    rgba[..., 3] = alpha
    panel = Image.fromarray(rgba)
    pen = ImageDraw.Draw(panel)
    pen.line([(1, 12), (1, 151)], fill=(248, 226, 189, 188), width=2)
    return panel, (65, 857)


def subject_frame(icon1, icon2, plaque, t):
    result = Image.new('RGBA', SIZE)
    p = ease(t, .665, .914)
    stamp(result, plaque, p, -24 * (1 - p))
    p = ease(t, .612, .898)
    stamp(result, icon1, p, 6 * (1 - p), 12 * (1 - p))
    p = ease(t, .700, .961)
    stamp(result, icon2, p, 8 * (1 - p), 12 * (1 - p))
    p = ease(t, .768, .957)
    if p:
        layer = ImageDraw.Draw(result)
        layer.line((1684, 483, round(1684 + p * 116), 483), fill=(247, 220, 174, int(213 * p)), width=2)
        layer.line((1693, 488, round(1693 + p * 98), 488), fill=(244, 182, 147, int(138 * p)), width=1)
    return result


def portrait_cutout(path):
    cutout = Image.open(path).convert('RGBA')
    alpha = cutout.getchannel('A')
    if alpha.getbbox() is None or alpha.getextrema()[0] == 255:
        raise ValueError('person.image must be a nonempty, transparent portrait cutout')
    cutout = cutout.crop(alpha.getbbox())
    pixels = np.asarray(cutout)
    luma = np.asarray(ImageOps.grayscale(cutout), dtype=np.float32) / 255
    luma = np.clip((luma - .055) * 1.075, 0, 1) ** .98
    original_blur = cv2.GaussianBlur(luma, (0, 0), 1.1)
    luma = np.clip(luma + (luma - original_blur) * .24, 0, 1)
    black = np.float32([17, 15, 15])
    cream = np.float32([246, 233, 208])
    normalized = np.empty_like(pixels)
    normalized[:, :, :3] = np.uint8(luma[..., None] * (cream - black) + black)
    normalized[:, :, 3] = pixels[:, :, 3]
    photo = Image.fromarray(normalized)

    w, h = photo.size
    scale = min(685 / w, 728 / h)
    photo = photo.resize((round(w * scale), round(h * scale)), RESAMPLE)
    w, h = photo.size
    rgba = np.array(photo)
    y, x = np.ogrid[:h, :w]
    base = 1 - ease_grid(y, h * .83, h * .998)
    shoulders = (1 - ease_grid(x, w * .84, w - 1) * ease_grid(y, h * .61, h * .87))
    shoulders *= 1 - (1 - ease_grid(x, 0, w * .14)) * ease_grid(y, h * .66, h * .92)
    lower_shoulders = np.clip((y / h - .65) / .24, 0, 1)
    side_edges = np.clip(1 - np.minimum(x, w - 1 - x) / (w * .06), 0, 1)
    shoulders *= 1 - lower_shoulders * side_edges
    rgba[..., 3] = np.uint8(rgba[..., 3] * base * shoulders)
    return Image.fromarray(rgba), (413 - w / 2, 1067 - h)


def read_emblem(path):
    """Retain the official mark's colors and proportions inside a circular medal."""
    original = ImageOps.exif_transpose(Image.open(path)).convert('RGBA')
    alpha = original.getchannel('A')
    if alpha.getextrema()[0] < 250:
        ink = np.asarray(alpha) > 28
    else:
        rgb = np.asarray(original, dtype=np.int16)[..., :3]
        border = np.median(np.vstack([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]]), axis=0)
        ink = np.max(np.abs(rgb - border), axis=-1) > 42
    ys, xs = np.nonzero(ink)
    if not xs.size:
        raise ValueError('emblem is empty or has no visible detail')
    box = (int(xs.min()), int(ys.min()), int(xs.max()+1), int(ys.max()+1))
    art = original.crop(box)
    ink = ink[box[1]:box[3], box[0]:box[2]]
    # A round official seal fills the disk. Shield and square marks fit entirely inside it.
    ih, iw = ink.shape
    norm_y, norm_x = np.ogrid[-1:1:complex(ih), -1:1:complex(iw)]
    circular = .92 < iw / ih < 1.09 and np.mean(ink[(norm_x**2 + norm_y**2) > 1.12]) < .085
    limit = 303 if circular else min(286, round(284 * max(art.size) / math.hypot(*art.size)))
    ratio = limit / max(art.size)
    art = art.resize(tuple(max(1, round(n*ratio)) for n in art.size), RESAMPLE)
    disk = Image.new('RGBA', (303, 303), (255, 252, 242, 255))
    disk.alpha_composite(art, ((303-art.width)//2, (303-art.height)//2))
    shape = Image.new('L', disk.size)
    ImageDraw.Draw(shape).ellipse((1,1,301,301), fill=255)
    disk.putalpha(shape)
    badge = Image.new('RGBA', (364,364))
    ImageDraw.Draw(badge).ellipse((22,24,340,342), fill=(94,8,5,155))
    badge = badge.filter(ImageFilter.GaussianBlur(10))
    pen = ImageDraw.Draw(badge)
    pen.ellipse((24,24,339,339), fill=(201,50,37,255), outline=(238,109,82,255), width=2)
    pen.ellipse((28,28,335,335), fill=(251,240,215,255), outline=(251,193,147,255), width=2)
    badge.alpha_composite(disk, (31,31))
    return badge


def subject_icon(path, center, extent):
    art = ImageOps.exif_transpose(Image.open(path)).convert('RGBA')
    alpha = art.getchannel('A')
    if not alpha.getbbox() or alpha.getextrema()[0] == 255:
        raise ValueError(f'{path}: use an icon PNG with a transparent background')
    art = art.crop(alpha.getbbox())
    scale = min(extent[0]/art.width, extent[1]/art.height)
    art = art.resize(tuple(max(1,round(v*scale)) for v in art.size), RESAMPLE)
    return art, (center[0] - art.width/2, center[1] - art.height/2)


@lru_cache(maxsize=96)
def face(fontfile, size, weight):
    selected = ImageFont.truetype(str(fontfile), size)
    if weight:
        try:
            selected.set_variation_by_name(weight)
        except (ValueError, OSError):
            pass  # A static font already has its selected weight.
    return selected


def system_fonts():
    fonts = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
    mac = Path('/System/Library/Fonts')
    linux = Path('/usr/share/fonts')
    return {
        'chinese': (fonts/'NotoSerifSC-VF.ttf', fonts/'simsun.ttc',
                    linux/'opentype/noto/NotoSerifCJK-Regular.ttc', mac/'Supplemental/Songti.ttc'),
        'english': (fonts/'times.ttf', linux/'truetype/liberation2/LiberationSerif-Regular.ttf',
                    linux/'truetype/liberation/LiberationSerif-Regular.ttf',
                    linux/'truetype/dejavu/DejaVuSerif.ttf', mac/'Supplemental/Times New Roman.ttf',
                    mac/'Times.ttc'),
        'sans': (fonts/'NotoSansSC-VF.ttf', fonts/'msyh.ttc',
                 linux/'opentype/noto/NotoSansCJK-Regular.ttc', mac/'PingFang.ttc'),
    }


def font_paths(overrides, resolve):
    paths = {}
    candidates = system_fonts()
    for key in ('chinese', 'english'):
        choices = candidates[key]
        options = [resolve(overrides[key])] if key in overrides else choices
        paths[key] = next((p for p in options if p.is_file()), None)
        if paths[key] is None:
            raise ValueError(f'Supply a readable serif font using fonts.{key}.')
    return paths


def fitted(text, x, y, size, box, path, weight='Regular', center=False, shadow=0):
    """Typeset from ink bounds; preserve whole text, including Latin descenders."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError('All captions must contain visible text.')
    text = text.strip()
    font = face(path, size, weight)
    left, top, right, bottom = font.getbbox(text)
    ratio = min(1, box[0]/max(1, right-left), box[1]/max(1, bottom-top))
    size = max(1, math.floor(size*ratio))
    while True:
        font = face(path,size,weight)
        left, top, right, bottom = font.getbbox(text)
        if (right-left <= box[0] and bottom-top <= box[1]) or size == 1:
            break
        size -= 1
    width, height = right-left, bottom-top
    label = Image.new('RGBA', (width+3,height+4))
    pen = ImageDraw.Draw(label)
    if shadow:
        pen.text((2-left,3-top), text,font=font,fill=INK+(shadow,))
    pen.text((-left,-top), text,font=font,fill=IVORY+(255,))
    return label, (x-width/2 if center else x, y)


def text_sprites(school, paths):
    zh, en = paths['chinese'], paths['english']
    subjects, person = school['subjects'], school['person']
    year = str(school['year'])
    labels = [
        (school['name'],82,98,82,(705,78),zh,'Black',False,104,(.545,.819,-21,0)),
        (school['english'],84,181,34,(690,48),en,'',False,0,(.559,.832,-17,0)),
        (person['name'],91,878,63,(534,79),zh,'Black',False,118,(.674,.900,-17,0)),
        (person['role'],92,966,32,(595,43),zh,'Medium',False,0,(.699,.910,-17,0)),
        (subjects[0]['name'],1343,245,26,(331,45),zh,'SemiBold',True,0,(.628,.915,6,10)),
        (subjects[1]['name'],1634,352,26,(360,47),zh,'SemiBold',True,0,(.712,.957,6,11)),
        (year,1742,436,49,(254,43),en,'',True,0,(.757,.943,43,0)),
        (' '.join(year)+'   ·   创校',1742,532,28,(310,47),zh,'SemiBold',True,0,(.781,.957,25,0)),
        ('校 训',1162,680,28,(210,46),zh,'SemiBold',False,116,(.764,.969,0,11)),
    ]
    motto = school['motto']
    if not isinstance(motto,list) or not motto:
        raise ValueError('motto must be a nonempty array of text lines')
    step = min(137, 273//len(motto))
    size = min(109, int(step*.84))
    for i, line in enumerate(motto):
        progress = i/max(1,len(motto)-1)
        timing = (.769+.038*progress, .978+.059*progress, 0,19+2*progress)
        labels.append((line,1155,735+i*step,size,(710,max(1,step-5)),zh,'Black',False,208,timing))
    return [(fitted(*args), timing) for *args, timing in labels]


def type_frame(labels, t):
    result = Image.new('RGBA',SIZE)
    for sprite,(start,end,dx,dy) in labels:
        p = ease(t,start,end)
        stamp(result,sprite,p,dx*(1-p),dy*(1-p))
    return result
