"""Prepare or check the evidence and artwork for one university reveal."""

import argparse
import hashlib
import json
import math
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlencode, urlparse


SOURCE_LABELS = {
    "identity": "学校全称与官方英文",
    "history": "建校年份与校训或校风",
    "person": "人物身份及肖像图注",
    "subject1": "第一学科的代表性依据",
    "subject2": "第二学科的代表性依据",
    "campus": "校园照片的建筑、校区及图注",
    "emblem": "官方校徽图样",
}


def template(name):
    return {
        "kind": "school", "name": name, "english": "", "year": "", "motto": [], "motto_label": "校训",
        "emblem": "assets/emblem.png",
        "person": {"name": "", "role": "", "original": "", "image": "assets/person.png"},
        "subjects": [{"name": "", "icon": f"assets/subject{i}.png"} for i in (1, 2)],
        "campus": {"image": "assets/campus.jpg", "landmark": "", "signage_text": "",
                   "signage_box": [], "landmark_box": [], "landmark_only_reason": ""},
        "sources": {key: {"school": name, "title": "", "url": "", "evidence": ""}
                    for key in SOURCE_LABELS},
    }


def guide(name):
    queries = [
        "官方网站 学校简介 英文名称 校训 校风 建校历史",
        "学校标识 视觉识别 校徽 下载",
        "知名校友 杰出校友 公开成就 官方校史",
        "历任校长 首任校长 校史馆 肖像",
        "现任校长 最新任命 学校领导 照片",
        "重点学科 优势学科 特色学科 学院简介",
        "校园风光 校门 楼顶 校名 牌匾 图片",
    ]
    lines = [f"# {name}资料核验", "", "先通过搜索定位官网，再打开原始网页识别发布者和正文图注。将支持最终采用内容的原页、原图说明填入 school.json 的 sources。",
             "", "## 定向查询", ""]
    for query in queries:
        url = "https://www.bing.com/search?" + urlencode({"q": f'"{name}" {query}'})
        lines.append(f"- [{query}]({url})")
    lines += ["", "## 核验笔记", "", "记录同名校、历史沿革、人物职务、图片原始署名或最终裁切等需要说明的事项。",
              "可把带图注的下载页、用户交付的原图或校史馆扫描页保存在 assets/originals。", ""]
    return "\n".join(lines)


def write_new(path, text):
    try:
        with path.open("x", encoding="utf-8") as file:
            file.write(text)
    except FileExistsError:
        pass


def school_folder(base, name):
    if (not name or name in {".", ".."} or name.endswith((".", " ")) or
            re.search(r'[\\/:*?"<>|\x00-\x1f]', name) or
            re.match(r"^(CON|AUX|PRN|NUL|COM[1-9]|LPT[1-9])(?:\.|$)", name, re.I)):
        raise ValueError("请提供可用作目录名的名称。")
    base = base.resolve()
    target = (base / name).resolve()
    if target.parent != base:
        raise ValueError("名称目录指向了任务根目录以外。")
    return target


def local_file(folder, value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("缺少本地素材路径")
    path = Path(value)
    if path.is_absolute():
        raise ValueError("请把资料放入本校目录并使用相对路径")
    path = (folder / path).resolve()
    if not path.is_relative_to(folder) or not path.is_file():
        raise ValueError(f"本校目录中找不到文件 {value}")
    return path


def present(value):
    return isinstance(value, str) and bool(value.strip())


def normalized_box(box):
    return (isinstance(box, list) and len(box) == 4 and
            all(isinstance(n, (int, float)) and not isinstance(n, bool) and math.isfinite(n) for n in box) and
            0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1)


def validate(config, folder, name):
    from PIL import Image, ImageOps
    from brand_art import load_mark

    errors, notes = [], []
    pictures = {}

    def fields(obj, keys, label):
        if not isinstance(obj, dict):
            errors.append(f"{label} 应为对象")
            return {}
        for key in keys:
            if not present(obj.get(key)):
                errors.append(f"{label}.{key} 尚未填写")
        return obj

    def picture(label, value, cutout):
        try:
            path = local_file(folder, value)
            with Image.open(path) as opened:
                img = ImageOps.exif_transpose(opened)
                img.load()
                if cutout:
                    alpha = img.convert("RGBA").getchannel("A")
                    lo, hi = alpha.getextrema()
                    if lo > 10 or hi < 128:
                        raise ValueError("缺少有效的透明背景或可见前景")
                pix = img.size
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest in pictures:
                errors.append(f"{label} 与 {pictures[digest]} 使用了相同文件")
            pictures[digest] = label
            return pix
        except (ValueError, OSError) as issue:
            errors.append(f"{label}：{issue}")
            return None

    if config.get("name") != name:
        errors.append(f"配置中的学校全称与本次指定的「{name}」不一致")
    fields(config, ["english"], "学校")
    year = str(config.get("year", ""))
    if not re.fullmatch(r"[0-9]{1,4}", year) or not 0 < int(year) <= date.today().year:
        errors.append("year 应为已核实的建校年份")
    motto = config.get("motto")
    if not isinstance(motto, list) or not motto or not all(present(s) for s in motto):
        errors.append("motto 应为按上屏顺序填写的非空校训或校风行数组")
    if config.get("motto_label", "校训") not in ("校训", "校风"):
        errors.append("motto_label 应为「校训」或「校风」")
    try:
        emblem = local_file(folder, config.get("emblem"))
        load_mark(emblem)
        pictures[hashlib.sha256(emblem.read_bytes()).hexdigest()] = "校徽"
    except (ValueError, OSError) as issue:
        errors.append(f"校徽：{issue}")
    p = fields(config.get("person"), ["name", "role"], "person")
    picture("人物肖像", p.get("image"), True)
    if config.get("kind") == "school" and not present(p.get("original")):
        errors.append("person.original 需要本人的照片或雕像原图，供版画身份与轮廓复查")
    if p.get("original"):
        try:
            with Image.open(local_file(folder, p["original"])) as original:
                original.verify()
        except (ValueError, OSError) as issue:
            errors.append(f"人物原图：{issue}")
    subjects = config.get("subjects")
    if not isinstance(subjects, list) or len(subjects) != 2:
        errors.append("subjects 需要两门学科")
    else:
        names = []
        for i, s in enumerate(subjects, 1):
            s = fields(s, ["name"], f"subjects[{i}]")
            names.append(s.get("name"))
            picture(f"学科图标 {i}", s.get("icon"), True)
        if names[0] == names[1]:
            errors.append("请分别填写两个学科")
    campus = fields(config.get("campus"), ["landmark"], "campus")
    size = picture("校园图", campus.get("image"), False)
    box = campus.get("signage_box")
    if box:
        if not normalized_box(box):
            errors.append("signage_box 需要原图正向显示下的归一化 [左, 上, 右, 下]，范围 0–1")
        elif size:
            w, h = size
            notes.append(f"牌匾在校园原图中为 {round((box[2]-box[0])*w)} × {round((box[3]-box[1])*h)} 像素。请在最终展开帧检查完整性和可读性。")
        if not present(campus.get("signage_text")):
            errors.append("请填写已从照片上辨认出的牌匾原文 signage_text")
    elif not present(campus.get("landmark_only_reason")):
        errors.append("标出校园图真实牌匾的 signage_box；选用无牌匾地标时，填写 landmark_only_reason")
    elif present(campus.get("signage_text")):
        errors.append("已记录牌匾文字，请补充 signage_box 以保护其构图")
    elif not normalized_box(campus.get("landmark_box")):
        errors.append("无牌匾地标需要用 landmark_box 标记在展开画面中应受保护的建筑特征")
    else:
        notes.append("校园图使用已注明理由的地标，请核对最终片中仍能辨认。")

    sources = config.get("sources")
    if not isinstance(sources, dict):
        errors.append("缺少 sources 来源记录")
        return errors, notes
    for key, label in SOURCE_LABELS.items():
        record = fields(sources.get(key), ["title", "evidence"], f"sources.{key}")
        if record.get("school") != name:
            errors.append(f"{label}的来源未关联本次学校")
        url = record.get("url", "")
        if isinstance(url, str) and url.strip():
            try:
                parsed = urlparse(url)
                host = parsed.hostname or ""
                if parsed.scheme not in ("http", "https") or not host:
                    raise ValueError
                if host in {"example.com", "example.org", "example.net"} or "bing.com/search" in url or "google.com/search" in url or "baidu.com/s?" in url:
                    raise ValueError
            except ValueError:
                errors.append(f"{label}需要实际来源网页")
        else:
            try:
                local_file(folder, record.get("file"))
            except ValueError:
                errors.append(f"{label}需要原始网页 url 或本校目录中可读取的来源 file")
    return errors, notes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("school", help="经用户指定的学校全称")
    parser.add_argument("--out", type=Path, required=True, help="学校专属子文件夹的父目录")
    parser.add_argument("--check", action="store_true", help="只读核查素材与资料配置")
    args = parser.parse_args()
    name = args.school.strip()
    try:
        folder = school_folder(args.out, name)
        config_file = folder / "school.json"
        if args.check or config_file.exists():
            config = json.loads(config_file.read_text(encoding="utf-8-sig"))
            if not isinstance(config, dict) or config.get("name") != name:
                raise ValueError(f"现有 school.json 未对应本次学校「{name}」，请核对目录与配置。")
        if args.check:
            errors, notes = validate(config, folder, name)
            for note in notes:
                print(note)
            for error in errors:
                print(error, file=sys.stderr)
            if errors:
                return 1
            print(f"{name} 资料结构与本地素材通过预检。")
        else:
            (folder / "assets" / "originals").mkdir(parents=True, exist_ok=True)
            write_new(config_file, json.dumps(template(name), ensure_ascii=False, indent=2) + "\n")
            write_new(folder / "research.md", guide(name))
            print(config_file)
        return 0
    except (OSError, ValueError, ImportError) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
