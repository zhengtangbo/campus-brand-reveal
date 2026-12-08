# 校企标识展开 · Campus Brand Reveal

给出一所学校或一家公司的名字，制作约三秒的横屏介绍动画。标识在中央拼合、上移，实景从下方展开；人物与信息入场后，多束光持续扫过画面直到末帧。输出为 **1920 × 1080、30 fps、92 帧（3.07 秒）的静音 H.264 MP4**，也可生成七层剪映草稿。

![虚构学校与公司的展开画面对照](examples/preview.jpg)

| 学校篇 | 公司篇 |
| --- | --- |
| 红底与原生校徽、校园地标、历任校长或杰出校友、学校特色、建校年份和校训或校风。 | 品牌色与官方标志、业务或园区实景、创始人、成立年份、重要事件和企业文化。 |
| [播放学校演示](examples/school-reference.mp4) | [播放公司演示](examples/company-reference.mp4) |

## 在 Codex 中使用

把本仓库克隆到个人技能目录，目录名保持为 `campus-brand-reveal`。例如在 Windows PowerShell 中运行：

```powershell
git clone https://github.com/zhengtangbo/campus-brand-reveal.git "$env:USERPROFILE/.codex/skills/campus-brand-reveal"
```

安装下节的渲染依赖后，在新会话中输入 `$campus-brand-reveal 上海交通大学、华为`。技能会逐项识别类型，指导助手查证资料、选图和准备配置，再调用本地脚本渲染。只使用命令行时，由你准备配置和素材。[技能说明](SKILL.md)

## 跑通两条示例

需要 Python 3.10 或更新版本、可运行的 `ffmpeg` 与 `ffprobe`、中文字体和西文衬线字体。FFmpeg 构建需支持 H.264、ProRes 4444 和 SVG 解码。以下命令从仓库根目录执行：

```sh
python -m pip install -r requirements.txt
python examples/prepare_demo.py --out jobs
python scripts/create_film.py "云汀示范学院" --jobs jobs --dest dist --video-only
python scripts/create_film.py "晴舟示范科技" --jobs jobs --dest dist --video-only
```

`dist/` 里是可播放的成片；每个实体制作目录中的 `review/` 位于本次的 `成片/` 版本内，包含导出抽帧、肖像对照和末段运动检查。两个示例均为虚构机构，标识、场景和人物由随仓脚本绘制，可离线重复生成。若系统缺少合适字体，可在配置的 `fonts.chinese` 和 `fonts.english` 指定实体目录内的字体文件。

## 制作自己的项目

```sh
python scripts/prepare_reveal.py "学校或公司名称" --kind company --out jobs
# 在 jobs/名称/ 补齐 company.json 与图像；学校用 --kind school 和 school.json
python scripts/create_film.py "学校或公司名称" --jobs jobs --dest dist --video-only
```

校徽和具有完整外轮廓的标志保留原生形状。横向字标等标志可配有来源依据的品牌底板，底板外侧保持透明。学校篇可将校名牌匾纳入取景，公司篇可给车身、门店或园区标志设置取景锚点。左下角的肖像使用带透明通道的 PNG，姓名和职务单独排版。选材和配置字段见[学校指南](references/sourcing.md)、[公司指南](references/company.md)及[人像指南](references/portraits.md)。

### 输出分层剪映草稿

在已安装剪映专业版的 Windows 设备上，按配套项目说明安装草稿工具及其 Python 依赖。然后把下例路径替换为草稿工具所在目录：

```sh
python scripts/create_film.py "晴舟示范科技" --jobs jobs --dest dist --editor-root "/path/to/jianying-editor" --register
```

草稿含背景、实景、扫光、标识、人物、图示和文字七条视觉轨道。去掉 `--register` 可生成独立草稿目录；只需视频时使用 `--video-only`。[剪映草稿工具](https://github.com/luoluoluo22/jianying-editor-skill)

## 许可

代码、文档和仓库自制的虚构演示素材采用 [MIT 许可证](LICENSE)。制作真实学校或公司时，请自行取得校徽、App 图标、照片、人物肖像和字体的相应使用权，并保留素材署名。第三方工具按各自许可使用。
