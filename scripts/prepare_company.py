"""Prepare the evidence, brand copy and local assets for a company reveal."""
import argparse
import json
import math
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image, ImageOps

from brand_art import DRAWINGS, load_mark
from prepare_school import local_file, present, school_folder, write_new


def template(name):
    return {
        'kind': 'company', 'name': name, 'english': '', 'year': '', 'event': '',
        'app': {'name': '', 'image': 'assets/logo.png', 'source': ''},
        'person': {'name': '', 'role': '', 'original': '', 'image': 'assets/person.png', 'source': ''},
        'scene': {'image': 'assets/scene.jpg', 'subject': '', 'source': '', 'credit': '',
                  'anchor': [0.5, 0.5, 696, 1], 'exposure': 0.70, 'saturation': 0.74},
        'products': [{'name': '', 'symbol': ''}, {'name': '', 'symbol': ''}],
        'statement': {'label': '', 'lines': []},
        'palette': {'base': '', 'edge': '', 'ink': '', 'accent': ''},
        'sources': {'identity': '', 'event': '', 'products': '', 'statement': ''},
    }


def load_company(path):
    path = path.resolve(strict=True)
    config = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(config, dict) or config.get('kind') != 'company':
        raise ValueError('company.json 需要 kind = company')
    folder = path.parent

    def required(obj, key, where=''):
        if not present(obj.get(key)):
            raise ValueError(f'请填写 {where}{key}')
        return obj[key].strip()

    def source(obj, key, where):
        value = required(obj, key, where)
        url = urlsplit(value)
        if not (url.scheme in ('https', 'http') and url.netloc):
            local_file(folder, value)  # An original document supplied alongside the artwork.

    def image(obj, key):
        with Image.open(local_file(folder, obj.get(key))) as raw:
            return ImageOps.exif_transpose(raw).convert('RGBA')

    for key in ('name', 'english', 'event'):
        required(config, key)
    year = str(config.get('year', ''))
    if not re.fullmatch(r'[0-9]{4}', year) or not 1 <= int(year) <= date.today().year:
        raise ValueError('year 需要与 event 对应的已核实年份')
    config['year'] = year
    for key in ('app', 'person', 'scene', 'statement', 'sources', 'palette'):
        if not isinstance(config.get(key), dict):
            raise ValueError(f'{key} 需要 JSON 对象')

    app, person, scene = config['app'], config['person'], config['scene']
    for key, obj in (('app', app), ('person', person), ('scene', scene)):
        source(obj, 'source', key+'.')
    required(app, 'name', 'app.')
    load_mark(local_file(folder, app.get('image')))
    for key in ('name', 'role'):
        required(person, key, 'person.')
    image(person, 'original')
    alpha = image(person, 'image').getchannel('A')
    if alpha.getextrema()[0] > 10 or alpha.getextrema()[1] < 128:
        raise ValueError('person.image 需要可见的透明背景肖像')

    required(scene, 'subject', 'scene.')
    image(scene, 'image')
    def finite(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
    anchor = scene.get('anchor', [.5, .5, 696, 1])
    if (not isinstance(anchor, list) or len(anchor) != 4 or not all(finite(v) for v in anchor)
            or not (0 <= anchor[0] <= 1 and 0 <= anchor[1] <= 1 and 0 <= anchor[2] <= 1080 and anchor[3] >= 1)):
        raise ValueError('scene.anchor 应为 [原图主体横坐标0–1, 纵坐标0–1, 画布目标高度0–1080, 放大倍数≥1]')
    for key, default in (('exposure', .70), ('saturation', .74)):
        value = scene.get(key, default)
        if not finite(value) or value < 0:
            raise ValueError(f'scene.{key} 需要有限非负数')

    products = config.get('products')
    if not isinstance(products, list) or not 1 <= len(products) <= 3:
        raise ValueError('products 需要 1–3 个代表产品或业务')
    labels = []
    for product in products:
        if not isinstance(product, dict):
            raise ValueError('每个产品需要对象格式')
        lines = product.get('lines')
        if 'lines' in product:
            if not isinstance(lines, list) or not 2 <= len(lines) <= 3 or not all(present(line) for line in lines):
                raise ValueError('products.lines 需要 2–3 行非空文字')
            label = product['name'].strip() if present(product.get('name')) else ' / '.join(lines)
        else:
            label = required(product, 'name', 'products.')
        labels.append(label)
        if product.get('icon'):
            local_file(folder, product['icon'])
        elif product.get('symbol') not in DRAWINGS:
            raise ValueError(f'{label} 需要内置 symbol 或透明 SVG/PNG 的 icon 路径')
    if len(set(labels)) != len(labels):
        raise ValueError('请核对重复的业务名称')

    required(config['statement'], 'label', 'statement.')
    lines = config['statement'].get('lines')
    if not isinstance(lines, list) or not 1 <= len(lines) <= 3 or not all(present(s) for s in lines):
        raise ValueError('statement.lines 请按含义分为 1–3 行')
    for key in ('base', 'edge', 'ink', 'accent'):
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', required(config['palette'], key, 'palette.')):
            raise ValueError(f'palette.{key} 请用 #RRGGBB 表示')
    for key in ('identity', 'event', 'products', 'statement'):
        source(config['sources'], key, 'sources.')
    return config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    name = args.name.strip()
    folder = school_folder(args.out, name)
    path = folder / 'company.json'
    if args.check:
        company = load_company(path)
        if company['name'] != name:
            raise ValueError('公司名称与配置不一致')
    else:
        (folder / 'assets' / 'originals').mkdir(parents=True, exist_ok=True)
        write_new(path, json.dumps(template(name), ensure_ascii=False, indent=2)+'\n')
        existing = json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(existing, dict) or existing.get('kind') != 'company' or existing.get('name') != name:
            raise ValueError('现有 company.json 与本次名称或类型不符，请核对工作目录')
    print(path)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError) as error:
        sys.exit(str(error))
