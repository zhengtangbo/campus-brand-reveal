"""Generate two fictional, fully local jobs to try both reveal animations."""
import argparse
import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image


ART = Path(__file__).resolve().parent / "art"
SCHOOL = "云汀示范学院"
COMPANY = "晴舟示范科技"
SOURCE = "assets/source.txt"
SCHOOL_FIELDS = ("identity", "history", "person", "subject1", "subject2", "campus", "emblem")


def svg(width, height, body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">{body}</svg>'


def rasterize(source, target):
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(source),
                    "-frames:v", "1", "-pix_fmt", "rgba", "-y", str(target)], check=True)


def write_art(folder, filename, markup):
    path = folder / (filename + ".svg")
    path.write_text(markup, encoding="utf-8")
    rasterize(path, folder / (filename + ".png"))


def emblem():
    rays = []
    for i in range(48):
        angle = 2 * math.pi * i / 48
        inner = 204 if i % 4 else 195
        points = [256 + r * f(angle) for r in (inner, 219) for f in (math.cos, math.sin)]
        rays.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f"/>' % tuple(points))
    return svg(512, 512, """
      <circle cx="256" cy="256" r="247" fill="#efe7d4" stroke="#1e494c" stroke-width="10"/>
      <circle cx="256" cy="256" r="227" fill="#245156"/>
      <g stroke="#eadec3" stroke-width="3">""" + "".join(rays) + """</g>
      <circle cx="256" cy="256" r="181" fill="none" stroke="#d7c79e" stroke-width="2"/>
      <circle cx="256" cy="175" r="26" fill="#e7b371"/>
      <path d="m135 264 67-63 42 38 42-57 93 82h-26l-65-57-41 54-43-38-48 41z" fill="#f3ead4"/>
      <path d="M134 282q56-20 122 15 64-35 122-15l-8 15q-60-10-114 22-56-32-114-22zm15 24q50-8 107 23 58-31 108-23l-7 13q-47-5-101 24-55-29-100-24z" fill="#eddec1"/>
      <path d="M206 364h100" stroke="#c8b582" stroke-width="2"/>
    """)


def app_icon():
    return svg(512, 512, """
      <rect width="512" height="512" fill="#103f43"/>
      <circle cx="363" cy="164" r="35" fill="#ffb775"/>
      <path d="M90 295 266 132l-43 120 109-43-55 86z" fill="#fff6df"/>
      <path d="m104 319 300-30-54 48-208 20z" fill="#73d2c2"/>
      <path d="m162 373 162-14" stroke="#fbc486" stroke-width="7" stroke-linecap="round"/>
    """)


def scenery(school):
    if school:
        windows = "".join(f'<rect x="{x}" y="{y}" width="27" height="44" rx="12"/>'
                          for x in range(249, 1205, 47) for y in (455, 532))
        columns = "".join(f'<path d="M{x} 450v155" stroke="#e9e3cf" stroke-width="17"/>'
                          for x in range(620, 831, 42))
        structure = """
          <path d="M720 247v-74" fill="none" stroke="#495855" stroke-width="4"/>
          <path d="M722 175q22 9 45 1l-9 19q-19 6-36-1z" fill="#ab6450"/>
          <path d="M0 684Q240 564 406 623 655 723 822 633 1140 502 1440 627v273H0" fill="#769086"/>
          <path d="M181 606V431l385-54 145 52 148-47 396 48v184z" fill="#c4c4b2"/>
          <path d="M180 421 565 363l156 48 143-44 395 54-6 12-389-44-145 47-154-49-380 47z" fill="#687a78"/>
          <g fill="#536a6c">""" + windows + """</g>
          <path d="M548 605V419l172-81 174 81v188Z" fill="#ded8c4"/>
          <path d="m529 421 191-99 193 99-8 13-185-74-184 74z" fill="#879391"/>
          <path d="M659 355v-68h124v68l-62-21z" fill="#e5ddc6"/>
          <path d="m649 290 71-49 74 49z" fill="#6b7e78"/>
          <circle cx="720" cy="307" r="14" fill="#4c676c"/><path d="M720 298v9l8 4" fill="none" stroke="#f4e9cc" stroke-width="2"/>
          <rect x="613" y="454" width="215" height="148" fill="#697b78"/>""" + columns + """
          <g fill="#c6bfa8"><path d="m582 603 274 0 19 13H561z"/><path d="m555 620 324 0 18 13H533z"/></g>
          <path d="M0 627q292-36 518 23 183 50 356 10 304-75 566-27v267H0z" fill="#a1a997"/>
          <path d="m385 900 287-248 86-10 347 258z" fill="#d3c9b1"/>
          <path d="M563 900 710 662m130 238L743 661" fill="none" stroke="#b0ab96" stroke-width="3"/>
        """
    else:
        windows = "".join(f'<path d="m{x} {382-(x-350)*.05:.1f}v108"/>'
                          for x in range(385, 1098, 32))
        structure = """
          <path d="M0 519q272-148 467-68 231 89 488 18 252-88 485-37v468H0z" fill="#6b9d98"/>
          <path d="M222 528V384l176-64 669-30 164 74v160z" fill="#d5dfcd"/>
          <path d="m207 381 192-78 674-32 174 87-5 18-178-72-660 31-189 63z" fill="#41666a"/>
          <path d="m348 382 759-39 3 144-762 37z" fill="#629392"/>
          <g stroke="#bed3c2" stroke-width="5">""" + windows + """</g>
          <path d="m185 520 1044-53 53 30-1061 66z" fill="#cbd3bd"/>
          <path d="M0 573q278-34 513-9t477-24q253-63 450-41v401H0z" fill="#4f8584"/>
          <path d="m447 632 548-53-35 45-401 66-78-13z" fill="#264f58"/>
          <path d="m453 629 547-56-11 16-541 65z" fill="#e5c59c"/>
          <path d="m508 622 57-74 215-25 108 54z" fill="#e2e5d1"/>
          <path d="m578 552 46-5-15 36-59 8zm62-8 50-6-8 35-58 8zm65-8 62-6 64 34-133 12z" fill="#426e72"/>
          <path d="m668 534 24-69m-12 41 74-11" stroke="#354e52" stroke-width="4"/>
          <path d="m393 711 492-67m-453 89 255-33m131-83 205-25m47 49 201-29m-833 35-152 16" fill="none" stroke="#a1c1ad" stroke-width="4"/>
        """
    return svg(1440, 900, """
      <defs><linearGradient id="sky" x2="0" y2="1" gradientUnits="objectBoundingBox"><stop stop-color="#88acb2"/><stop offset="1" stop-color="#edddbb"/></linearGradient></defs>
      <rect width="1440" height="900" fill="url(#sky)"/>
      <circle cx="1040" cy="150" r="63" fill="#eed4a4"/>
      <path d="M0 397q109-61 224-85 72-14 161 23 116 29 222-14 185-92 315-32 141 70 280 15 115-54 238-25v295H0z" fill="#a1b5ac"/>
      <path d="M0 471q180-100 335-76t270-26q195-61 377-5t458-58v253H0z" fill="#8ca59c"/>
    """ + structure)


def subject_icon(second):
    marks = ('<path d="m34 158 74-96 86 96zm24-19 24-31 25 10 20-18 37 39"/><circle cx="159" cy="65" r="13"/>' if not second else
             '<path d="m31 157 56-80 39 56 23-34 40 58zM59 167h115"/><circle cx="138" cy="64" r="12"/>')
    return svg(220, 220, '<g fill="none" stroke="#efe4ca" stroke-linejoin="round" stroke-width="6">' + marks + '</g>')


def create_job(folder, school):
    name = SCHOOL if school else COMPANY
    art = folder / "assets"
    art.mkdir()
    (art / "source.txt").write_text(
        f"{name}是本仓库的虚构演示机构。人物、标识、建筑、文案和年份均为作者原创演示设定。"
        "插画由 examples/prepare_demo.py 与 examples/art 中的矢量图生成。\n",
        encoding="utf-8")
    write_art(art, "mark", emblem() if school else app_icon())
    write_art(art, "scene", scenery(school))
    rasterize(ART / ("scholar.svg" if school else "engineer.svg"), art / "portrait.png")
    with Image.open(art / "portrait.png") as portrait:
        sheet = Image.new("RGB", portrait.size, "#b5aa96")
        sheet.paste(portrait, mask=portrait.getchannel("A"))
        sheet.save(art / "portrait-sheet.jpg", quality=92)
    person = dict(name="林知微" if school else "叶行舟", role="示范学院讲席教授（虚构）" if school else "示范科技创始人（虚构）",
                  image="assets/portrait.png", original="assets/portrait-sheet.jpg")
    if school:
        write_art(art, "geometry", subject_icon(False))
        write_art(art, "ecology", subject_icon(True))
        data = dict(kind="school", name=name, english="Yunting Art Institute", year="1956",
                    motto=["问水知源", "观物致远"], emblem="assets/mark.png", person=person,
                    subjects=[{"name": "空间设计", "icon": "assets/geometry.png"},
                              {"name": "景观生态", "icon": "assets/ecology.png"}],
                    campus={"image": "assets/scene.png", "landmark": "云汀钟阁",
                            "landmark_box": [0.459, 0.270, 0.541, 0.374],
                            "landmark_only_reason": "原创演示建筑；取钟面及三角屋面作为地标。"},
                    sources={key: {"school":name, "title":"原创演示设定", "file":SOURCE,
                                   "evidence":"本仓库示例脚本中的虚构图样与文字。"} for key in SCHOOL_FIELDS})
    else:
        person["source"] = SOURCE
        data = dict(kind="company", name=name, english="Qingzhou Design Lab", year="2014",
                    event="实验室创立", person=person, app={"name":"晴舟", "image":"assets/mark.png", "source":SOURCE},
                    scene={"image":"assets/scene.png", "subject":"晴舟水岸实验室及测试艇",
                           "source":SOURCE, "credit":"原创矢量插画", "anchor":[0.5,0.66,690,1.0]},
                    products=[{"name":"航线规划","symbol":"globe"}, {"name":"船舶云图","symbol":"cloud"}],
                    statement={"label":"设计主张", "lines":["向水而行","以简致远"]},
                    palette={"base":"#2e7f7f","edge":"#164347","ink":"#fff4da","accent":"#ffd18f"},
                    sources={key:SOURCE for key in ("identity","event","products","statement")})
    filename = ("school" if school else "company") + ".json"
    (folder / filename).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="Directory that will contain both example jobs.")
    args = parser.parse_args()
    if not shutil.which("ffmpeg"):
        parser.exit(1, "FFmpeg with SVG decoding support is required.\n")
    args.out.mkdir(parents=True, exist_ok=True)
    for name in (SCHOOL, COMPANY):
        target = args.out / name
        if target.exists():
            print(f"Skipping existing job: {target}")
            continue
        with tempfile.TemporaryDirectory(dir=args.out) as tmp:
            job = Path(tmp) / name
            job.mkdir()
            create_job(job, name == SCHOOL)
            job.rename(target)
        print(target)


if __name__ == "__main__":
    main()
