"""Small, company-specific business illustrations for the right-hand panels."""
from functools import lru_cache
from io import BytesIO
import subprocess
import tempfile
from pathlib import Path
from PIL import Image, ImageOps

# Each drawing occupies a 96 × 64 design space shared by all nine films.
DRAWINGS = {
'delivery': '<circle cx="25" cy="49" r="8"/><circle cx="72" cy="49" r="8"/><rect x="15" y="21" width="19" height="14" rx="2"/><path d="m15 48 5-11h18l10 11h9l10-15-5-9m-3 0h6m-40 26h17l5 3h11l12-5"/><circle cx="48" cy="12" r="6"/><path d="M41 13h15m-8 6-9 5-6 9 13 1 6 6-2 7m-4-22 6 6h10M7 27h5m-8 6h7"/>',
'shopping': '<path d="M26 23h47l4 33H22zM36 27V17q0-12 12-12t12 12v10m-7 1-12 15h9l-3 9 15-17h-9zM12 30h10M7 38h13m-9 8h8"/>',
'group': '<path d="M21 29h53l-5 26H27z M34 28l9-14m11 0 8 14 M35 39v7m12-7v7m12-7v7"/><circle cx="24" cy="13" r="4"/><circle cx="72" cy="13" r="4"/><path d="M17 23q7-8 14 0m34 0q7-8 14 0"/>',
'fresh': '<path d="M18 39q17-8 45-6-15 17-40 18-8 1-5-12z M31 39l5 4m7-8 4 4m12-5q-3-12 4-18 5 6 4 12 10-10 20-7-4 11-22 13"/><path d="M37 31q-9-8-3-16 3-4 9 1 7-5 11 1 3 5-1 10m-10-11q-1-7 3-10"/>',
'music': '<path d="M38 43V12q6 11 21 12v9c-7 0-13-2-18-5v17c0 9-7 14-15 13-8-2-10-9-7-15 3-6 8-8 14-7v7q-5-1-7 3t3 5q9 1 9-8z"/><path d="M63 18q9 4 15 1m-13 22q6 1 11-1"/>',
'press': '<path d="M20 12h50v39q0 4 4 4H26q-6 0-6-6zM70 23h9v27q0 5-5 5"/><path d="M28 20h33m-33 7h14v11H28zm20 0h13m-13 6h13m-33 12h33"/>',
'watermelon': '<path d="M14 21q35 13 67-6-1 34-32 37-23 1-35-31z M19 28q31 13 57-5"/><path d="m44 30 12 5-10 7zm-11 4 2 3m27-6 1 3"/>',
'pay': '<path d="M22 23V12h14m25 0h13v11M22 42v12h14m24 0h14V42M16 33h65"/><path d="M31 20h9v8h-9zm23 0h10v8H54zM30 40h9v8h-9zm20 0h8v7h7v-7"/>',
'chain': '<path d="m20 23 13-8 14 8v16l-14 9-13-9zm0 0 13 8 14-8m-14 8v17m14-17 15-8 13 8v15l-13 8-15-8m0-15 15 8 13-8m-13 8v15"/>',
'bag': '<path d="M23 22h48l4 33H19z M35 25v-9q0-11 12-11t13 11v9"/><path d="M34 39q14 10 26-4m-7 0h7v7"/>',
'cat': '<path d="m23 28-3-15 17 8q10-4 22 0l16-9-2 17q8 16-5 23-16 10-37 2-17-7-8-26z"/><path d="m31 35 7 1m19 0 7-1m-20 6 5 3 5-3m-5 3v4m-31-8 14 2m-12 5 12-1m31-4 13-3m-13 7 12 1"/>',
'wechat': '<path d="M58 28c3-13-7-21-21-21S13 16 13 27q0 10 10 15l-2 9 11-6q8 2 13-1"/><path d="M47 45c-8-13 3-25 15-25 15-1 23 7 23 16q0 8-9 14l2 8-10-5q-12 3-21-8z"/><circle cx="28" cy="24" r="1.5"/><circle cx="43" cy="24" r="1.5"/><circle cx="57" cy="34" r="1.3"/><circle cx="70" cy="34" r="1.3"/>',
'penguin':'<path d="M34 27q-2-18 14-20t17 20q10 9 8 18l-7-5q1 10-5 15l4 4H50l-4-2-8 2H27l6-6q-5-6-4-14l-7 6q-2-9 12-18z"/><path d="M33 30q16 8 31 0l2 6q-16 9-35 1z M44 22q5-3 11 0-5 5-11 0z"/><circle cx="44" cy="17" r="1.2"/><circle cx="54" cy="17" r="1.2"/>',
'cloud':'<path d="M27 46c-14 0-18-16-7-22q3-2 6-2C32 4 53 4 60 19q15-4 20 9c5 12-4 18-13 18z"/><path d="M36 50v6m13-6v9m13-9v6"/>',
'ai':'<path d="M19 13h45q7 0 7 7v21q0 6-7 6H39L25 56l3-9h-9q-5 0-5-7V20q0-7 5-7z"/><path d="m34 37 7-17 8 17m-12-5h9m8-12v17m21-25 2-6 2 6 6 2-6 2-2 6-2-6-5-2z"/>',
'car':'<path d="m21 30 6-12q2-4 6-4h30q5 0 7 5l5 11m-54 0q26-4 54 0l5 7v13H16V37zm6 21v5h7v-5m30 0v5h7v-5 M25 38h9m28 0h9m-32 4h15"/><path d="M44 12V8h10v4m-19-2q-5 2-7 5m32-5q5 1 8 5"/>',
'video':'<rect x="18" y="26" width="47" height="29" rx="6"/><circle cx="30" cy="15" r="9"/><circle cx="52" cy="15" r="9"/><path d="m65 35 15-8v26l-15-8zm-29-1 12 6-12 8z"/>',
'screen':'<rect x="14" y="17" width="66" height="37" rx="6"/><path d="m33 5 11 12m15-12-12 12m-22 33-4 7m48-7 4 7m-42-19 7-12 7 12m-11-4h8m16-7q-9-4-9 6t10 4"/>',
'ride':'<path d="M15 46q0-7 7-9l8-12q2-4 8-4h16q5 0 8 5l6 8 8 3q4 2 4 7v5H15zM31 34h29m-15-12v11"/><circle cx="30" cy="49" r="6"/><circle cx="64" cy="49" r="6"/><path d="M72 10q0-7 7-7t7 7q0 4-7 12-7-8-7-12zm6 0h2"/>',
'luggage':'<rect x="20" y="20" width="43" height="33" rx="5"/><path d="M32 20v-9h16v9m-20 7v17m25-17v17m-25 9v4m27-4v4"/><path d="m64 19 14-7 5 1-8 8 1 11-3 2-5-10-7 3-2-2z"/>',
'globe':'<circle cx="43" cy="31" r="22"/><path d="M21 31h44m-22-22q-19 22 0 44m0-44q16 19 5 37M25 19q16 9 34 1m-34 22q10-5 20-4"/><path d="m57 47 21-10 7 1-12 11 1 8-4 2-4-7-10 3-3-3z"/>',
}

def svg_image(path):
    data = subprocess.check_output(['ffmpeg','-nostdin','-v','error','-i',str(path),'-frames:v','1',
                                    '-pix_fmt','rgba','-c:v','png','-f','image2pipe','pipe:1'])
    with Image.open(BytesIO(data)) as result:
        return result.convert('RGBA')


def load_mark(path):
    """Read official artwork and trim transparent pixels without changing its colors."""
    if path.suffix.lower() == '.svg':
        try:
            artwork = svg_image(path)
        except subprocess.CalledProcessError as error:
            raise ValueError(f'无法读取标识 SVG：{path.name}') from error
    else:
        with Image.open(path) as original:
            artwork = ImageOps.exif_transpose(original).convert('RGBA')
    visible = artwork.getchannel('A').getbbox()
    if visible is None:
        raise ValueError(f'品牌标识为空：{path.name}')
    return artwork.crop(visible)


@lru_cache(maxsize=80)
def illustration(key, color):
    raw = (f'<svg xmlns="http://www.w3.org/2000/svg" width="384" height="256" viewBox="0 0 96 64">'
           f'<g fill="none" stroke="{color}" stroke-width="1.95" stroke-linecap="round" stroke-linejoin="round">'
           + DRAWINGS[key] + '</g></svg>').encode()
    with tempfile.TemporaryDirectory() as temp:
        svg=Path(temp)/'icon.svg'
        svg.write_bytes(raw)
        return svg_image(svg).resize((174,116),Image.Resampling.LANCZOS)


def custom_icon(path):
    if path.suffix.lower() == '.svg':
        source = svg_image(path)
    else:
        with Image.open(path) as original:
            source = ImageOps.exif_transpose(original).convert('RGBA')
    alpha = source.getchannel('A')
    if alpha.getextrema()[0] > 10 or not alpha.getbbox():
        raise ValueError(f'业务图示需要可见的图形和透明底：{path.name}')
    return ImageOps.contain(source.crop(alpha.getbbox()), (155,102), method=Image.Resampling.LANCZOS)
