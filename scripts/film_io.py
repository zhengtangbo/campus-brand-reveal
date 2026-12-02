"""Shared timing, asset paths and validation for silent, layered reveal clips."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from prepare_school import school_folder


SKILL = Path(__file__).resolve().parent.parent
WIDTH, HEIGHT, FPS = 1920, 1080, 30
MOTION_FRAMES = TOTAL_FRAMES = 92
COVER_FRAME = 62
TRACKS = (
    ('background.png', '红色背景'),
    ('campus.mov', '校园展开'),
    ('light.mov', '展开后扫光'),
    ('emblem.mov', '校徽'),
    ('portrait.mov', '人物肖像'),
    ('subjects.mov', '学科图示及校史装饰'),
    ('typography.mov', '校名、学科、人物与校训'),
)


def track_layout(config):
    if config.get('kind') != 'company':
        return TRACKS
    labels = ('品牌背景', '品牌场景', '展开后扫光', 'App 图标', '人物肖像', '业务图示', '品牌文字')
    return tuple((file, label) for (file, _), label in zip(TRACKS, labels))


def draft_title(config):
    suffix = '·我有一个大厂梦' if config.get('kind') == 'company' else '·校徽展开'
    return config['name'] + suffix


def arguments(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--config', type=Path, required=True, help='学校或公司的 JSON 配置')
    parser.add_argument('--layers', type=Path, required=True, help='含 motion.mp4 和分层素材的目录')
    parser.add_argument('--out', type=Path, required=True, help='本次版本的输出目录')
    return parser


def load_job(args):
    with args.config.open(encoding='utf-8-sig') as source:
        data = json.load(source)
    name = data.get('name')
    if not isinstance(name, str) or not name or name != name.strip():
        raise ValueError('配置需包含与机构目录对应的 name。')
    out = args.out.resolve()
    school_folder(out, name)
    layers = args.layers.resolve(strict=True)
    out.mkdir(parents=True, exist_ok=True)
    return data, layers, out


def micros(frame):
    return round(frame * 1_000_000 / FPS)


def run_ffmpeg(*args):
    subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-v', 'error', '-y', *map(str, args)], check=True)


def probe(path):
    out = subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(path)])
    return json.loads(out)['streams']


def check_video(path, frames, *, alpha=False, audio=None):
    streams = probe(path)
    videos = [entry for entry in streams if entry['codec_type'] == 'video']
    if len(videos) != 1:
        raise ValueError(f'{path.name} 应包含一个视频流。')
    video = videos[0]
    if (video.get('width'), video.get('height'), video.get('avg_frame_rate'), str(video.get('nb_frames'))) != (
        WIDTH, HEIGHT, f'{FPS}/1', str(frames)
    ):
        raise ValueError(f'{path.name} 应为 {WIDTH}×{HEIGHT}、{FPS} fps、{frames} 帧。')
    if alpha and (video.get('codec_name') != 'prores' or not video.get('pix_fmt', '').startswith('yuva444')):
        raise ValueError(f'{path.name} 应为带 Alpha 的 ProRes 4444。')
    if audio is not None and bool(any(entry['codec_type'] == 'audio' for entry in streams)) != audio:
        raise ValueError(f'{path.name} 的音频流与预期不符。')
    return video


def file_digest(path):
    digest = hashlib.sha256()
    with path.open('rb') as source:
        while block := source.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def load_json(path):
    with path.open(encoding='utf-8-sig') as source:
        return json.load(source)


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
