"""Build, verify and optionally register a portable seven-layer silent Jianying draft."""
from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from draft_registration import available_folder, finalize_draft, register
from film_io import (COVER_FRAME, FPS, HEIGHT, MOTION_FRAMES, SKILL, WIDTH, arguments, check_video,
                     draft_title, file_digest, load_job, load_json, micros, probe, run_ffmpeg, track_layout)

DURATION = micros(MOTION_FRAMES)


def editor_scripts(override):
    env = os.environ.get('JY_SKILL_ROOT')
    codex_dir = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex').expanduser()
    candidates = [override] if override else ([Path(env).expanduser()] if env else [
        SKILL.parent / 'jianying-editor', codex_dir / 'skills' / 'jianying-editor'])
    for root in candidates:
        if root and (root / 'scripts' / 'jy_wrapper.py').is_file():
            return root.resolve() / 'scripts'
    raise FileNotFoundError('找不到 jianying-editor。请使用 --editor-root 或 JY_SKILL_ROOT 指定技能目录，'
                            '或在 create_film.py 后添加 --video-only 仅导出动画。')


def verify_draft(folder, target, tracks):
    content = load_json(folder / 'draft_info.json')
    metadata = load_json(folder / 'draft_meta_info.json')
    if load_json(folder / 'draft_content.json') != content:
        raise RuntimeError('剪映时间线文件不一致。')
    canvas = content['canvas_config']
    if (canvas['width'], canvas['height'], content['fps'], content['duration']) != (WIDTH, HEIGHT, FPS, DURATION):
        raise RuntimeError('草稿画幅、帧率或时长不符。')
    if (content['name'] != target.name or metadata['draft_id'] != content['id']
            or metadata['draft_fold_path'] != target.as_posix() or metadata['tm_duration'] != DURATION
            or not (folder / metadata['draft_cover']).is_file()):
        raise RuntimeError('剪映草稿索引元数据或封面不完整。')
    assets = content['materials']
    if assets['audios'] or len(content['tracks']) != len(tracks) or len(assets['videos']) != len(tracks):
        raise RuntimeError('草稿应当只包含七条画面轨。')
    videos = {item['id']: item for item in assets['videos']}
    by_label = {track['name']: track for track in content['tracks']}
    interval = {'start': 0, 'duration': DURATION}
    for order, (filename, label) in enumerate(tracks):
        track = by_label[label]
        segment, = track['segments']
        media = videos[segment['material_id']]
        if (track['type'] != 'video' or segment['render_index'] != order
                or segment['source_timerange'] != interval or segment['target_timerange'] != interval
                or segment['volume'] != 0 or segment['common_keyframes']
                or media['path'] != (target / 'materials' / filename).as_posix()
                or not (folder / 'materials' / filename).is_file()):
            raise RuntimeError(f'素材、时长或图层顺序不符：{label}')


def build(staging, target, layers, preview, tracks):
    from jy_wrapper import JyProject
    from pyJianYingDraft import TrackType, VideoMaterial, VideoSegment, trange

    with redirect_stdout(sys.stderr):
        project = JyProject(target.name, width=WIDTH, height=HEIGHT, drafts_root=str(staging), overwrite=False)
    project.script.fps = FPS
    folder = staging / target.name
    materials = folder / 'materials'
    materials.mkdir()
    for order, (filename, label) in enumerate(tracks):
        source = layers / filename
        destination = materials / filename
        shutil.copyfile(source, destination)
        if file_digest(source) != file_digest(destination):
            raise RuntimeError(f'复制后素材校验失败：{filename}')
        material = VideoMaterial(str(destination), material_name=label + destination.suffix)
        material.width, material.height = WIDTH, HEIGHT
        if destination.suffix == '.png':
            material.material_type, material.duration = 'photo', 10_800_000_000
        else:
            material.duration = DURATION
        clip = VideoSegment(material, trange(0, DURATION), source_timerange=trange(0, DURATION), volume=0)
        project.script.add_track(TrackType.video, label, relative_index=order)
        project.script.add_segment(clip, label)
    with redirect_stdout(sys.stderr):
        if project.save().get('status') != 'SUCCESS':
            raise RuntimeError('剪映草稿未成功写入。')

    run_ffmpeg('-i', preview, '-vf', f'select=eq(n\\,{COVER_FRAME}),scale=640:-2', '-frames:v', '1',
               '-q:v', '2', '-update', '1', folder / 'draft_cover.jpg')
    finalize_draft(folder, target)
    verify_draft(folder, target, tracks)
    folder.rename(target)


def make(args):
    config, layers, out = load_job(args)
    preview = out / (config['name'] + '.mp4')
    if not preview.is_file():
        preview = layers / 'motion.mp4'
    check_video(preview, MOTION_FRAMES, audio=False)
    tracks = track_layout(config)
    for filename, _ in tracks:
        source = layers / filename
        if source.suffix == '.mov':
            check_video(source, MOTION_FRAMES, alpha=True, audio=False)
        else:
            image, = probe(source)
            if (image['codec_name'], image['width'], image['height']) != ('png', WIDTH, HEIGHT):
                raise ValueError(f'{filename} 应为 {WIDTH}×{HEIGHT} 的 PNG。')
    sys.path.insert(0, str(editor_scripts(args.editor_root)))
    title = draft_title(config)
    drafts = out / 'draft'
    drafts.mkdir(exist_ok=True)
    staged = available_folder(drafts, title)
    with tempfile.TemporaryDirectory(prefix='.draft-', dir=drafts) as temporary:
        build(Path(temporary), staged, layers, preview, tracks)
    installed = None
    if args.register:
        from jy_wrapper import get_default_drafts_root
        root = args.draft_root or Path(get_default_drafts_root())
        installed = register(staged, root, title)
        verify_draft(installed, installed, tracks)
    report = {'draft_name': (installed or staged).name, 'staged_draft': str(staged),
              'registered_draft': str(installed) if installed else None, 'video_tracks': len(tracks),
              'audio_tracks': 0, 'frames': MOTION_FRAMES, 'fps': FPS}
    print(json.dumps(report, ensure_ascii=False))
    return report


if __name__ == '__main__':
    cli = arguments(__doc__)
    cli.add_argument('--register', action='store_true', help='登记到剪映草稿库')
    cli.add_argument('--draft-root', type=Path, help='自选现有的剪映草稿库位置')
    cli.add_argument('--editor-root', type=Path, help='jianying-editor 的技能目录')
    try:
        make(cli.parse_args())
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        cli.exit(1, f'{error}\n')
