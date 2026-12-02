"""Stage a new Jianying draft and optionally add exactly one catalog entry."""

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
from time import monotonic, sleep, time_ns
from uuid import uuid4

from film_io import load_json, write_json
from prepare_school import school_folder


def available_folder(root, title, registered=()):
    taken = {entry.name.casefold() for entry in root.iterdir()}
    taken.update(name.casefold() for name in registered)
    name, version = title, 1
    while name.casefold() in taken:
        version += 1
        name = f'{title}（{version}）'
    return school_folder(root, name)


def finalize_draft(folder, target):
    """Point all media at the copy's self-contained materials directory."""
    draft = folder / 'draft_info.json'
    content = load_json(draft)
    identity = str(uuid4()).upper()
    stamp = time_ns() // 1000
    content.update(id=identity, name=target.name, create_time=stamp // 1_000_000,
                   update_time=stamp // 1_000_000)
    for kind in ('videos', 'audios'):
        for material in content['materials'][kind]:
            filename = Path(material['path']).name
            local = folder / 'materials' / filename
            if not local.is_file() or local.is_symlink():
                raise FileNotFoundError(f'草稿素材缺失：{local}')
            material['path'] = (target / 'materials' / filename).as_posix()
    write_json(draft, content)
    shutil.copyfile(draft, folder / 'draft_content.json')

    meta_file = folder / 'draft_meta_info.json'
    meta = load_json(meta_file)
    meta.update(draft_id=identity, draft_name=target.name, draft_cover='draft_cover.jpg',
                draft_fold_path=target.as_posix(), draft_root_path=str(target.parent),
                tm_duration=content['duration'], tm_draft_create=stamp, tm_draft_modified=stamp,
                draft_timeline_materials_size_=sum(p.stat().st_size for p in (folder / 'materials').iterdir()))
    write_json(meta_file, meta)
    return meta


@contextmanager
def catalog_lock(root):
    """Serialize batch registrations from this renderer; Jianying writes are checked separately."""
    from errno import EACCES, EAGAIN
    key = hashlib.sha256(os.path.normcase(str(root)).encode('utf-8')).hexdigest()
    lockfile = Path(tempfile.gettempdir()) / ('campus-brand-reveal-' + key + '.lock')
    with lockfile.open('a+b') as file:
        if file.seek(0, os.SEEK_END) == 0:
            file.write(b'0')
            file.flush()
        file.seek(0)
        if os.name == 'nt':
            import msvcrt
            acquire = lambda: msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            acquire = lambda: fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        deadline = monotonic() + 90
        while True:
            try:
                acquire()
                break
            except OSError as exc:
                if exc.errno not in (EACCES, EAGAIN) or monotonic() >= deadline:
                    raise
                sleep(0.15)
        # Closing the handle also releases the lock after an exception or process exit.
        yield


def register(staged, root, title):
    root = root.resolve(strict=True)
    with catalog_lock(root):
        return _register(staged, root, title)


def _register(staged, root, title):
    catalog = root / 'root_meta_info.json'
    if not catalog.is_file() or catalog.is_symlink():
        raise FileNotFoundError(f'找不到本机剪映草稿索引：{catalog}')
    original = catalog.read_bytes()
    listing = json.loads(original)
    existing = listing.get('all_draft_store')
    if not isinstance(existing, list) or not all(isinstance(record, dict) for record in existing):
        raise ValueError('无法识别剪映草稿索引结构。')
    reserved = [str(record.get('draft_name', '')) for record in existing]
    reserved.extend(Path(str(record.get('draft_fold_path', ''))).name for record in existing)
    target = available_folder(root, title, reserved)

    # The copy, catalog update and rollback stay on the target drive.
    with tempfile.TemporaryDirectory(prefix='.reveal-draft-', dir=root) as temporary:
        temporary = Path(temporary).resolve(strict=True)
        if temporary.parent != root or target.parent != root:
            raise ValueError('草稿安装目标超出剪映目录。')
        new_folder = temporary / 'project'
        shutil.copytree(staged, new_folder)
        meta = finalize_draft(new_folder, target)
        entry = {key: meta[key] for key in ('draft_id', 'draft_name', 'draft_fold_path', 'draft_root_path',
                                            'tm_duration', 'tm_draft_create', 'tm_draft_modified')}
        entry.update(draft_json_file=str(target / 'draft_content.json'), draft_cover=str(target / 'draft_cover.jpg'),
                     draft_timeline_materials_size=meta['draft_timeline_materials_size_'],
                     draft_is_invisible=False, draft_is_cloud_temp_draft=False, draft_is_web_article_video=False,
                     draft_is_ai_shorts=False, draft_is_infinite_canvas_draft=False, draft_is_pippit_draft=False,
                     draft_type='', draft_new_version='', cloud_draft_cover=False, cloud_draft_sync=False,
                     streaming_edit_draft_ready=True, tm_draft_removed=0)
        listing['all_draft_store'] = [entry, *existing]
        if type(listing.get('draft_ids')) is int:
            listing['draft_ids'] += 1
        new_catalog = temporary / catalog.name
        write_json(new_catalog, listing)
        if os.path.lexists(target) or catalog.read_bytes() != original:
            raise RuntimeError('剪映索引有并发更新。请保留暂存草稿并重试登记。')
        new_folder.rename(target)
        try:
            if catalog.read_bytes() != original:
                raise RuntimeError('剪映索引有并发更新。请保留暂存草稿并重试登记。')
            os.replace(new_catalog, catalog)
        except Exception:
            if target.resolve(strict=True).parent == root and load_json(target / 'draft_meta_info.json')['draft_id'] == meta['draft_id']:
                target.rename(new_folder)
            raise
    if sum(record.get('draft_id') == meta['draft_id'] for record in load_json(catalog)['all_draft_store']) != 1:
        raise RuntimeError(f'草稿已复制，但索引的新增条目未保留：{target}')
    return target
