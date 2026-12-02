"""Prepare a school or company job without changing an existing configuration."""

import argparse
import re
import subprocess
import sys
from pathlib import Path

from prepare_school import school_folder


SCRIPTS = Path(__file__).resolve().parent
COMPANY_ALIASES = {
    '美团', '拼多多', '抖音', '字节跳动', '蚂蚁集团', '淘天', '淘宝',
    '阿里', '阿里巴巴', '腾讯', '百度', '快手', '滴滴', '携程', '华为', 'huawei',
    'meituan', 'pinduoduo', 'douyin', 'bytedance', 'tencent', 'baidu',
    'kuaishou', 'didi', 'ctrip', 'trip.com',
}
SCHOOL_ALIASES = {'中科大', '中国科大', '清华', '北大', '合工大', 'ustc'}


def choose_kind(name, folder, explicit=None):
    existing = [kind for kind in ('school', 'company') if (folder / (kind + '.json')).is_file()]
    if explicit:
        if existing and explicit not in existing:
            raise ValueError('此目录已有另一类别的配置。请检查实体名称或改用独立的制作目录。')
        return explicit
    if len(existing) == 1:
        return existing[0]
    if len(existing) == 2:
        raise ValueError('目录包含两类配置。请按本次对象指定 --kind school 或 --kind company。')
    normalized = name.strip().casefold()
    if (normalized in COMPANY_ALIASES or
            re.search(r'(?:公司|集团)(?:[（(].+[）)])?$|\b(?:inc\.?|corp\.?|ltd\.?|group|corporation)\s*$', normalized)):
        return 'company'
    if (normalized in SCHOOL_ALIASES or
            re.search(r'(?:大学|学院|中学|学校)(?:[（(].+[）)]|.{0,12}校区)?$|\b(?:university|college|polytechnic)\b', normalized)):
        return 'school'
    raise ValueError('名称本身不足以判定类别。请依据上下文或机构主页识别，再用 --kind school 或 --kind company 执行。')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--kind', choices=('school', 'company'), help='已从语境或来源确认的实体类别')
    args = parser.parse_args()
    name = args.name.strip()
    try:
        kind = choose_kind(name, school_folder(args.out, name), args.kind)
    except ValueError as exc:
        parser.exit(2, str(exc) + '\n')
    return subprocess.run([sys.executable, '-B', '-X', 'utf8', str(SCRIPTS / ('prepare_' + kind + '.py')),
                           name, '--out', str(args.out)]).returncode


if __name__ == '__main__':
    sys.exit(main())
