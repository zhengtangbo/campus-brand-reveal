"""Export the uninterrupted H.264 animation with a video-only MP4 container."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

from film_io import FPS, MOTION_FRAMES, arguments, check_video, load_job, run_ffmpeg


def comment(config):
    """Keep the original source credits with the MP4, even when it is shared alone."""
    if config.get('credits'):
        return str(config['credits'])
    if config.get('kind') != 'company':
        return ''
    scene, person, app = (config[key] for key in ('scene', 'person', 'app'))
    lines = ['场景摄影（裁切、调色、动态扫光）：' +
             ' '.join(str(scene[key]) for key in ('credit','source','license') if scene.get(key)),
             '人物版画参考：' + person['name'] + ' ' + person['source'],
             '应用图标：' + app['name'] + ' ' + app['source']]
    return '\n'.join(lines)


def finish(args):
    config, layers, out = load_job(args)
    motion = layers / 'motion.mp4'
    stream = check_video(motion, MOTION_FRAMES, audio=False)
    if stream['codec_name'] != 'h264':
        raise ValueError('分层渲染的 motion.mp4 须使用 H.264。')
    result = out / (config['name'] + '.mp4')
    with tempfile.TemporaryDirectory(prefix='.film-', dir=out) as temporary:
        staged = Path(temporary) / 'video.mp4'
        metadata = ['-metadata', 'title=' + config['name']]
        attribution = comment(config)
        if attribution:
            metadata += ['-metadata', 'comment=' + attribution]
        run_ffmpeg('-i', motion, '-map', '0:v:0', '-c:v', 'copy', '-an', *metadata,
                   '-movie_timescale', '30000', '-movflags', '+faststart', staged)
        check_video(staged, MOTION_FRAMES, audio=False)
        os.replace(staged, result)
    print(json.dumps({'video': str(result), 'frames': MOTION_FRAMES,
                      'fps': FPS, 'audio_tracks': 0}, ensure_ascii=False))
    return result


if __name__ == '__main__':
    parser = arguments(__doc__)
    try:
        finish(parser.parse_args())
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'{error}\n')
