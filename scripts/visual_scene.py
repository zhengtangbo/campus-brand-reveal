"""Campus framing, photographic tone and the rotating fan of optical light."""
import cv2
import numpy as np
from PIL import Image, ImageOps

from visual_parts import CX, H, W, TRANSPARENT, ease, ease_grid, mark_reveal_y

X = np.arange(W, dtype=np.float32)[None, :]
Y = np.arange(H, dtype=np.float32)[:, None]

# Radial irradiance sampled every half degree. Closely spaced shoulders are essential
# to the softer appearance of the rotating light; the beam interval is 40 degrees.
PROFILE = np.float32([
    1,.9875,.9522,.9006,.8336,.754,.6723,.5932,.5167,.4507,.3915,.3416,.3004,
    .2653,.2389,.212,.1893,.1683,.1485,.1298,.1139,.0986,.0849,.0734,.0619,
    .052,.0437,.0348,.0273,.0215,.0164,.0131,.0101,.0085,.0057,.0032,.0017,
    .0004,0,0,0,
])


def framing(width, height, campus, inset=0):
    """Anchor all four corners of the EXIF-corrected safe box inside the open triangle."""
    values = campus.get('signage_box') or campus.get('landmark_box')
    if values is None or len(values) != 4:
        raise ValueError('campus requires signage_box or landmark_box = [left,top,right,bottom] in 0..1')
    x0,y0,x1,y1 = np.asarray(values, dtype=float)
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise ValueError('campus signage_box/landmark_box must use normalized increasing coordinates')
    ax, ay = (x0+x1)*width/2, (y0+y1)*height/2
    bw, bh = (x1-x0)*width, (y1-y0)*height
    # Fit the annotated box between the portrait and motto and below the emblem.
    apex = mark_reveal_y(1, inset)
    slope = 1093/(H-apex)
    # The widest permitted portrait can reach x=755.5. The motto starts at x=1155.
    # An annotation at x=960 and at most 384 px wide clears both, even with a broad face.
    max_scale = min(384/bw, 280/bh, (657-apex-22/slope)/(bh/2+bw/(2*slope)))
    preferred = float(campus.get('zoom',1.025))*W/width
    if not np.isfinite(preferred) or preferred <= 0:
        raise ValueError('campus.zoom must be a positive width multiplier')
    scale = min(preferred, max_scale)
    def anchor_y(s):
        return max(447, 400 + bh*s/2, apex + (bw*s/2+22)/slope + bh*s/2)
    # Increase magnification only where the real photograph would end in the triangle.
    # Below y=976 the triangle fills the entire canvas width.
    for _ in range(12):
        cy = anchor_y(scale)
        needed = max(CX/ax, CX/(width-ax), (H-cy)/(height-ay), (cy-apex)/ay)
        if needed <= scale+1e-5:
            break
        scale = min(needed, max_scale)
    cy = anchor_y(scale)
    if max(CX/ax, CX/(width-ax),(H-cy)/(height-ay),(cy-apex)/ay) > scale*1.011:
        raise ValueError('Campus photo cannot cover the triangle while preserving the annotated area. '
                         'Use a wider photo with the sign or landmark closer to the middle.')
    if campus.get('signage_box') and (bw*scale < 48 or bh*scale < 9):
        raise ValueError('Campus sign would be too small. Choose a closer photo with readable lettering.')
    return ax,ay,scale,cy,bw*scale,bh*scale


def grade_campus(path, campus, inset=0):
    with Image.open(path) as photo:
        source = np.asarray(ImageOps.exif_transpose(photo).convert('RGB'))
    height, width = source.shape[:2]
    ax,ay,scale,cy,bw,bh = framing(width,height,campus,inset)
    sx = np.broadcast_to((X-CX)/scale+ax,(H,W)).astype(np.float32)
    sy = np.broadcast_to((Y-cy)/scale+ay,(H,W)).astype(np.float32)
    raw = cv2.remap(source,sx,sy,cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE).astype(np.float32)/255
    lum = raw @ np.float32([.213,.715,.072])
    r,g,b = raw.transpose(2,0,1)
    leaf = ease_grid(g-r*.73-b*.27,.034,.128)
    turf = ease_grid(Y,904,961)*ease_grid(g-.63*r-.37*b,.03,.13)
    sky = np.clip((.70*b+.30*g-r-.015)/.18,0,1)*np.clip((cy+228-Y)/135,0,1)
    sky = np.maximum(sky,ease_grid(lum,.74,.92)*np.clip((cy+115-Y)/74,0,1))
    # Keep light-colored stone and isolated glass from sharing the sky response.
    # The largest bright/cool connected sky regions must reach the top of the photograph.
    count, regions = cv2.connectedComponents(np.uint8(sky > .28), connectivity=8)
    top = np.unique(regions[:min(60,H), :])
    valid = np.zeros(count, np.float32)
    valid[top[top != 0]] = 1
    sky *= cv2.GaussianBlur(valid[regions],(0,0),2)
    shade = 11+111*np.power(lum,1.08)
    tex = np.stack([shade*1.025,shade*.90,shade*.86],-1)
    tex += (raw-lum[...,None])*np.float32([25,21,23])
    sky_color = np.stack([53+lum*55,41+lum*60,52+lum*59],-1)
    tex += (sky_color-tex)*(sky*.82)[...,None]
    tex += turf[...,None]*np.float32([-5,-10,-20])
    tex -= leaf[...,None]*np.float32([3,4,2])
    tex *= (1-.13*np.exp(-((X-1490)/480)**2-((Y-878)/209)**2))[...,None]
    tex[...,2] -= 2.2+3.3*sky
    # Give dark letters and pale surrounding facade independent contrast.
    sign_zone = np.exp(-((X-CX)/max(80,.72*bw))**2-((Y-cy)/max(36,.95*bh))**2)
    ink = ease_grid(lum,.25,.60)
    tex += ((21*ink-11*(1-ink))*sign_zone)[...,None]
    wall_gain = np.sqrt(np.maximum(tex,2)/58)*np.float32([79,71,65])
    sky_gain = np.sqrt(np.maximum(tex,2)/90)*np.float32([112,103,98])
    gain = wall_gain+(sky_gain-wall_gain)*sky[...,None]
    ground = ease_grid(Y,903,974)*.54+turf*.42
    gravel_gain = np.float32([78,62,44])*(.80+.23*np.clip(lum/.48,0,1.4))[...,None]
    gain += (gravel_gain-gain)*ground[...,None]
    gain[...,2] -= 4.2*sky+2.3
    gain *= (1-.14*turf)[...,None]
    dark_window = (1-ease_grid(lum,.072,.27))*(1-sky)
    gain *= (1-.53*dark_window)[...,None]
    gain *= (1-.76*(1-ink)*sign_zone)[...,None]
    high = np.minimum(tex+gain*(1-.03*sign_zone[...,None]),250.)
    return np.uint8(np.clip(tex,0,255)), np.uint8(np.clip(high,0,255))


class SceneLight:
    def __init__(self, highlight, inset=0):
        self.color = Image.fromarray(highlight).convert('RGBA')
        self.inset = inset
        self.angles = np.rad2deg(np.arctan2(X-CX,np.maximum(1,Y-mark_reveal_y(1, inset))))
        self.lut = np.interp(np.arange(256)/12.75,np.arange(len(PROFILE))*.5,PROFILE).astype('float32')

    def frame(self, t):
        if t < .397:
            return TRANSPARENT
        center = mark_reveal_y(t, self.inset)
        spread = (13+1080*ease(t,.395,.84))*ease(t,.395,.49)
        inside = ease_grid((Y-center)*spread/(H-center)-np.abs(X-CX),6,15)
        angles = self.angles if t >= .79 else np.rad2deg(np.arctan2(X-CX,np.maximum(1,Y-center)))
        phase = -34.69288136*t+29.66742256
        distance = np.abs((angles-phase+20)%40-20)
        weights = cv2.LUT(np.uint8(np.clip(distance*12.75,0,255)),self.lut)
        result = self.color.copy()
        result.putalpha(Image.fromarray(np.uint8(weights*inside*ease(t,.4,.65)*255)))
        return result
