"""Render the silent App icon reveal and its seven editable Jianying layers."""
import argparse
import math
import os
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter, ImageOps

from brand_art import custom_icon, illustration
from film_io import TRACKS, check_video
from prepare_company import load_company
from prepare_school import local_file
from render_layers import OVERLAYS, SETTLED, encoder, premultiplied
import visual_parts as visual
from visual_scene import SceneLight

X = np.arange(visual.W, dtype=np.float32)[None, :]
Y = np.arange(visual.H, dtype=np.float32)[:, None]
CREAM = (255, 247, 225)
PRODUCT_CENTERS = {
    1: [(1510,165)],
    2: [(1348,139),(1633,226)],
    3: [(1238,115),(1483,165),(1728,215)],
}


def text_sprite(text, position, path, size, color, *, width, weight=None, center=False, shadow=False):
    """Fit long company and product names into the same slots as the series samples."""
    font = visual.face(path, size, weight)
    left, top, right, bottom = font.getbbox(text)
    if right-left > width:
        font = visual.face(path, max(1, int(size*width/(right-left))), weight)
        left, top, right, bottom = font.getbbox(text)
    w, h = right-left, bottom-top
    obj = Image.new('RGBA', (w+14,h+15))
    if shadow:
        ImageDraw.Draw(obj).text((6-left,6-top),text,font=font,fill=(0,0,0,200))
        obj = obj.filter(ImageFilter.GaussianBlur(3))
    ImageDraw.Draw(obj).text((3-left,3-top),text,font=font,fill=color+(255,))
    x, y = position
    return obj, (x-w/2 if center else x, y)


class CompanyScene:
    def __init__(self, path):
        self.brand = load_company(path)
        folder = path.resolve().parent
        def asset(value):
            return local_file(folder, value)
        palette = self.brand['palette']
        self.base, self.edge, self.ink, self.accent = [
            ImageColor.getrgb(palette[key]) for key in ('base', 'edge', 'ink', 'accent')]
        self.background = self.make_background()
        self.badge = self.make_badge(asset(self.brand['app']['image']))
        self.slices = visual.badge_slices(self.badge)
        self.portrait = visual.portrait_cutout(asset(self.brand['person']['image']))
        self.texture, exposed = self.grade_scene(asset(self.brand['scene']['image']))
        self.light = SceneLight(exposed)
        self.products = [custom_icon(asset(p['icon'])) if p.get('icon') else illustration(p['symbol'], palette['ink'])
                         for p in self.brand['products']]
        self.centers = PRODUCT_CENTERS[len(self.products)]
        fonts = self.brand.get('fonts', {})
        self.fonts = visual.font_paths(fonts, asset)
        if fonts.get('sans'):
            self.fonts['sans'] = asset(fonts['sans'])
        else:
            self.fonts['sans'] = next((p for p in visual.system_fonts()['sans'] if p.is_file()),
                                      self.fonts['chinese'])
        self.labels = self.make_labels()
        self.plaque = self.make_plaque()

    def make_background(self):
        center, edge = np.float32(self.base), np.float32(self.edge)
        falloff = np.exp(-((X-830)/1200)**2 - ((Y-270)/940)**2)
        noise = np.random.default_rng(117).normal(0,.67,visual.SIZE[::-1]).astype(np.float32)
        background = edge + (center-edge)*falloff[...,None] + noise[...,None]
        if self.brand['palette'].get('split_glow'):
            background += np.exp(-((X-70)/400)**2-((Y-1040)/745)**2)[...,None]*[1,15,17]
            background += np.exp(-((X-1870)/430)**2-((Y-45)/660)**2)[...,None]*[21,0,9]
        return Image.fromarray(np.uint8(background.clip(0,255))).convert('RGBA')

    def make_badge(self, path):
        with Image.open(path) as image:
            source = image.convert('RGBA')
        side = source.width
        mask = Image.new('L', source.size)
        ImageDraw.Draw(mask).rounded_rectangle((0,0,side-1,side-1),round(.218*side),fill=255)
        source.putalpha(ImageChops.multiply(source.getchannel('A'),mask))
        art = source.resize((297,297),Image.Resampling.LANCZOS)
        piece = Image.new('RGBA',(364,364))
        dark = tuple(round(c*.30) for c in self.edge)
        ImageDraw.Draw(piece).rounded_rectangle((35,42,333,339),radius=65,fill=dark+(185,))
        piece = piece.filter(ImageFilter.GaussianBlur(10))
        ImageDraw.Draw(piece).rounded_rectangle((31,31,332,332),radius=61,fill=dark+(255,),
                                                outline=self.accent+(255,),width=2)
        piece.alpha_composite(art,(34,34))
        return piece

    def grade_scene(self, path):
        geometry = self.brand['scene']
        with Image.open(path) as original:
            source = ImageOps.exif_transpose(original).convert('RGB')
        width, height = source.size
        x, y, canvas_y, zoom = geometry.get('anchor',[.5,.5,696,1])
        scale = max(visual.W/width,850/height)*zoom
        left = np.clip(visual.CX-x*width*scale, visual.W-width*scale, 0)
        top = np.clip(canvas_y-y*height*scale, visual.H-height*scale, 348)
        transform = np.float32([[scale,0,left],[0,scale,top]])
        raw = cv2.warpAffine(np.asarray(source),transform,visual.SIZE,flags=cv2.INTER_CUBIC,
                             borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
        luma = raw @ np.float32([.2126,.7152,.0722])
        shadow = np.clip((X-1000)/640,0,1)*np.clip((Y-610)/240,0,1)
        saturation, exposure = geometry.get('saturation',.74), geometry.get('exposure',.70)
        texture = ((luma[...,None]+(raw-luma[...,None])*saturation)*exposure+10)*(1-.57*shadow[...,None])
        response = (.28+.79*np.sqrt(np.clip(luma/225,0,1)))*(1-.65*shadow)
        light = np.float32(self.accent)*.14+np.float32([66,65,63])
        exposed = texture+response[...,None]*light
        return np.uint8(texture.clip(0,255)),np.uint8(exposed.clip(0,251))

    def make_labels(self):
        brand = self.brand
        sans, serif, english = self.fonts['sans'], self.fonts['chinese'], self.fonts['english']
        labels = []
        def add(text, position, font, size, color, width, timing, **style):
            labels.append((text_sprite(text, position, font, size, color, width=width, **style),timing))
        add(brand['name'],(78,85),sans,95 if len(brand['name'])<=4 else 84,self.ink,681,(.50,.80,-24,0),weight='Black')
        add(brand['english'],(80,206),english,47,self.ink,678,(.55,.82,-19,0))
        add(brand['person']['name'],(90,855),serif,76,CREAM,550,(.65,.92,-19,0),weight='Black')
        add(brand['person']['role'],(92,960),sans,34,CREAM,605,(.70,.94,-15,0),weight='Medium')
        add(brand['year'],(1709,413),english,82,self.ink,295,(.75,.95,21,0),center=True)
        add(brand['event'],(1709,518),sans,28,self.ink,326,(.78,.98,18,0),weight='Medium',center=True)
        add(brand['statement']['label'],(1131,707),sans,30,self.accent,640,(.73,.96,0,14),weight='Bold',shadow=True)
        for i, (product,(x,y)) in enumerate(zip(brand['products'],self.centers)):
            width = 228 if len(self.products)==3 else 275
            add(product['name'],(x,y+70),sans,30,self.ink,width,(.60+.035*i,.88+.032*i,6,10),weight='Bold',center=True)
        lines = brand['statement']['lines']
        size = min(83, max(1,535//max(map(len,lines))))
        for i,line in enumerate(lines):
            add(line,(1124,777+i*120),serif,size,CREAM,720,(.77+i*.04,.99+i*.05,0,18),weight='Black',shadow=True)
        return labels

    def make_plaque(self):
        image = Image.new('RGBA',(715,174),tuple(round(c*.24+8) for c in self.edge))
        strength = 237*(1-visual.ease_grid(np.arange(715)[None,:],365,705))
        image.putalpha(Image.fromarray(np.uint8(np.broadcast_to(strength,(174,715)))))
        ImageDraw.Draw(image).line((2,9,2,158),fill=self.accent,width=4)
        return image, (62,849)

    def graphics(self,t):
        layer = Image.new('RGBA',visual.SIZE)
        p = visual.ease(t,.63,.90)
        visual.stamp(layer,self.plaque,p,-18*(1-p),0)
        for i,(icon,(x,y)) in enumerate(zip(self.products,self.centers)):
            p = visual.ease(t,.58+i*.034,.89+i*.032)
            visual.stamp(layer,(icon,(x-icon.width/2,y-icon.height/2)),p,8*(1-p),10*(1-p))
        p = visual.ease(t,.75,.96)
        if p:
            ImageDraw.Draw(layer).line((1639,503,round(1639+143*p),503),fill=self.ink+(round(205*p),),width=2)
        return layer

    def triangle(self,t):
        rise, spread = visual.ease(t,.34,.79), visual.ease(t,.395,.84)
        if not spread:
            return visual.TRANSPARENT
        center_y = 540-310*rise
        slope = (13+1080*spread)*visual.ease(t,.395,.49)/(visual.H-center_y)
        dist = (np.abs(X-visual.CX)-np.maximum(0,Y-center_y)*slope)/math.hypot(1,slope)
        visible = (Y>=center_y)*visual.ease(t,.395,.49)
        def plate(color,alpha):
            layer = Image.new('RGBA',visual.SIZE,color)
            layer.putalpha(Image.fromarray(np.uint8(np.clip(alpha*visible,0,1)*255)))
            return layer
        edge_color = tuple(round(c*.30) for c in self.edge)
        result = plate(edge_color,.64*np.exp(-.5*(dist/8.)**2))
        field = Image.fromarray(self.texture).convert('RGBA')
        field.putalpha(Image.fromarray(np.uint8(255*np.clip(.75-dist/1.4,0,1)*visible)))
        result.alpha_composite(field)
        result.alpha_composite(plate(self.base,np.clip(1.27-np.abs(dist)/3.2,0,1)))
        result.alpha_composite(plate(self.accent,np.clip(1.2-np.abs(dist+1)/1.3,0,1)))
        return result

    def layers_at(self,t):
        portrait = Image.new('RGBA',visual.SIZE)
        p = visual.ease(t,.558,.895)
        visual.stamp(portrait,self.portrait,p,-53*(1-p),14*(1-p))
        return dict(campus=self.triangle(t),emblem=visual.badge_frame(self.badge,self.slices,t),
                    portrait=portrait,subjects=self.graphics(t),typography=visual.type_frame(self.labels,t))

    def encode(self,staging):
        self.background.convert('RGB').save(staging/'background.png')
        processes = {}
        with (staging/'encoding.log').open('w+b') as log:
            try:
                for name in OVERLAYS:
                    count = visual.FRAMES if name=='light' else SETTLED
                    processes[name] = encoder(staging/(name+'.mov'),count,False,log)
                processes['motion'] = encoder(staging/'motion.mp4',visual.FRAMES,True,log)
                for i in range(visual.FRAMES):
                    t = i/visual.FPS
                    if i < SETTLED:
                        parts = self.layers_at(t)
                        bottom = Image.alpha_composite(self.background,parts['campus'])
                        top = parts['emblem'].copy()
                        for name in ('portrait','subjects','typography'):
                            top.alpha_composite(parts[name])
                        for name,part in parts.items():
                            processes[name].stdin.write(premultiplied(part))
                    light = self.light.frame(t)
                    frame = Image.alpha_composite(bottom,light)
                    frame.alpha_composite(top)
                    processes['light'].stdin.write(premultiplied(light))
                    processes['motion'].stdin.write(frame.convert('RGB').tobytes())
                for process in processes.values():
                    process.stdin.close()
                if any([process.wait() for process in processes.values()]):
                    raise RuntimeError('FFmpeg 编码失败')
            except BaseException as error:
                for process in processes.values():
                    if process.poll() is None:
                        process.kill()
                    process.wait()
                log.seek(0)
                details = log.read().decode('utf8',errors='replace').strip()
                if details:
                    raise RuntimeError(details) from error
                raise


def render(config, output):
    cv2.setNumThreads(2)
    scene = CompanyScene(config)
    output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.render-',dir=output) as tmp:
        staging = Path(tmp)
        scene.encode(staging)
        for name in OVERLAYS:
            check_video(staging/(name+'.mov'),visual.FRAMES,alpha=True,audio=False)
        check_video(staging/'motion.mp4',visual.FRAMES,audio=False)
        for filename in [name for name,_ in TRACKS]+['motion.mp4']:
            os.replace(staging/filename,output/filename)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--config',type=Path,required=True)
    cli.add_argument('--out',type=Path,required=True)
    args = cli.parse_args()
    render(args.config,args.out)
    print(args.out.resolve())
