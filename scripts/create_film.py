"""Render one researched school or company as a three-second silent MP4 and Jianying draft."""
import argparse
from itertools import count
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

from film_io import load_json, write_json
from finish_film import finish
from make_draft import editor_scripts, make
from prepare_school import local_file, school_folder
from publish_film import publish

SCRIPTS = Path(__file__).resolve().parent


def run(script, *args):
    subprocess.run([sys.executable, '-B', '-X', 'utf8', str(SCRIPTS / script), *map(str, args)], check=True)


def new_revision(folder):
    for index in count(1):
        output = folder / ('成片' if index == 1 else f'成片（{index}）')
        try:
            output.mkdir()
            return output
        except FileExistsError:
            continue


def resolve_config(folder, kind):
    options = [kind] if kind else ['school', 'company']
    configs = [(k, folder / (k+'.json')) for k in options if (folder / (k+'.json')).is_file()]
    if not configs:
        raise ValueError(f'{folder} 缺少已核验的制作配置。请按对象运行 prepare_school.py 或 prepare_company.py，备齐资料后继续。')
    if len(configs) > 1:
        raise ValueError('同一名称含两类配置，请用 --kind school 或 --kind company 选择。')
    return configs[0]


def create(args):
    name = args.name.strip()
    directory = school_folder(args.jobs, name)
    kind, config = resolve_config(directory, args.kind)
    info = load_json(config)
    if info.get('name') != name or info.get('kind', 'school') != kind:
        raise ValueError('配置中的对象类别或名称与本次制作不一致。')
    run(f'prepare_{kind}.py', name, '--out', args.jobs, '--check')
    if not args.video_only:
        editor_scripts(args.editor_root)
    if args.reference is not None and not args.reference.is_file():
        raise FileNotFoundError(f'找不到参考视频：{args.reference}')
    version = new_revision(directory)
    layers = version / 'layers'
    renderer = 'company_render.py' if kind == 'company' else 'render_layers.py'
    run(renderer, '--config', config, '--out', layers)
    # Load the image review libraries after the renderer releases its full-size frame buffers.
    from review_film import verify
    from review_portrait import review as review_portrait
    settings = SimpleNamespace(config=config, layers=layers, out=version, register=args.register,
                               draft_root=args.draft_root, editor_root=args.editor_root)
    video = finish(settings)
    reviews = version / 'review'
    review = verify(video, layers/'motion.mp4', reviews, kind, args.reference)
    person = info['person']
    original = local_file(directory, person['original']) if person.get('original') else None
    review_portrait(local_file(directory, person['image']), video, reviews/'portrait.jpg', original)
    draft = {} if args.video_only else make(settings)
    delivered = publish(video, args.dest) if args.dest else video
    report = {**draft, 'kind': kind, 'name': name, 'video': str(delivered.resolve()),
              'frames': review['frames'], 'fps': review['fps'], 'audio_tracks': review['audio_streams'],
              'comparison':str(reviews/'comparison.jpg'), 'portrait_review':str(reviews/'portrait.jpg')}
    write_json(version/'result.json', report)
    print(f'成片：{delivered.resolve()}')
    if draft:
        print(f"草稿：{draft['registered_draft'] or draft['staged_draft']}")
    print(f'验收：{reviews}')
    return report


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('name', help='已备齐素材的学校、公司或产品名称')
    cli.add_argument('--jobs', type=Path, default=Path.cwd()/'标识展开制作', help='含各对象子目录的工作目录')
    cli.add_argument('--kind', choices=['school','company'], help='同一名称的配置共存时指定类别')
    cli.add_argument('--dest', type=Path, help='把通过验收的 MP4 复制到交付目录根层')
    output = cli.add_mutually_exclusive_group()
    output.add_argument('--register', action='store_true', help='把七层草稿登记到剪映首页')
    output.add_argument('--video-only', action='store_true', help='只制作 MP4、视觉图层与验收图，无需安装剪映草稿依赖')
    cli.add_argument('--reference', type=Path, help='用于画面对照的本地参考视频')
    cli.add_argument('--draft-root', type=Path, help='覆盖剪映本地草稿库')
    cli.add_argument('--editor-root', type=Path, help='覆盖 jianying-editor 技能位置')
    try:
        create(cli.parse_args())
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        cli.exit(1, f'{error}\n')
