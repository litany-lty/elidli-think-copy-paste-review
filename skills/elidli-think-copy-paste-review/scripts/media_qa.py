#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""media_qa.py —— 创作验收工具：视频、图片、声音都能用

只依赖 ffmpeg / ffprobe 和 Python 3.8+ 标准库，macOS、Linux、Windows 都能直接跑
（Windows 上把 python3 换成 python 或 py）。

子命令
  shots    拆参考视频：找镜头切点、截代表帧，生成联系表和拆解表骨架
  sheet    视频联系表：均匀抽帧拼成一张图，一眼看完整片
  frame    截帧标注：给视频的某一帧或一张图片画框写字，用来和用户确认"是不是这里"
  grid     多版本对比图：几张图（或几段视频的同一时刻）拼成一张带标签的图，交给用户挑
  compare  两版并排：图片对图片、视频对视频，同高度左右并排，并报亮度和饱和度差
  ab       响度对齐：把两段声音调到一样响再试听，避开"响的更好听"的陷阱
  check    技术验收：视频的规格、黑场、卡帧、重复帧、静音、响度、峰值；图片的尺寸和格式

例子
  python3 media_qa.py shots 参考.mp4 -o brief/参考
  python3 media_qa.py sheet versions/v03.mp4 -n 20
  python3 media_qa.py frame versions/v03.mp4 --t 1:12.5 --box 820,300,160,220 --label "剑穗穿模"
  python3 media_qa.py frame 封面v2.png --box 40,60,300,120 --label "标题太挤"
  python3 media_qa.py grid 封面A.png 封面B.png 封面C.png --names "A 暖色,B 冷色,C 水墨"
  python3 media_qa.py compare 参考.png 封面v3.png
  python3 media_qa.py ab 配乐_v1.mp3 配乐_v2.mp3
  python3 media_qa.py check renders/final.mp4 --size 1920x1080 --fps 30 --min-sec 90
"""

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

FF = ["ffmpeg", "-hide_banner", "-nostdin", "-y"]
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff")
_cache = {}

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except Exception:
        pass


# ---------------------------------------------------------------- 基础工具

def die(msg, code=2):
    print("错误：" + msg, file=sys.stderr)
    sys.exit(code)


def note(msg):
    print(msg, file=sys.stderr)


def need_tools():
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            die("找不到 %s。macOS：brew install ffmpeg；Windows：winget install Gyan.FFmpeg；"
                "Ubuntu：sudo apt install ffmpeg" % tool)


def run(cmd, check=True, cwd=None):
    p = subprocess.run(cmd, stdin=subprocess.DEVNULL, cwd=cwd,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out = p.stdout.decode("utf-8", "replace")
    err = p.stderr.decode("utf-8", "replace")
    if check and p.returncode != 0:
        tail = "\n".join(err.strip().splitlines()[-12:])
        die("ffmpeg 执行失败：\n" + tail)
    return p.returncode, out, err


def ratio(s):
    try:
        n, d = str(s).split("/")
        n, d = float(n), float(d)
        return n / d if d else 0.0
    except ValueError:
        try:
            return float(s)
        except (TypeError, ValueError):
            return 0.0


def tc(sec):
    """秒 -> 分:秒.十分位，比如 72.5 -> 1:12.5"""
    sec = round(max(sec, 0.0), 1)
    m, s = divmod(sec, 60)
    return "%d:%04.1f" % (m, s)


def parse_t(s):
    """接受 75、75.5、1:15.5、0:01:15.5"""
    try:
        t = 0.0
        for part in str(s).split(":"):
            t = t * 60 + float(part)
        return t
    except ValueError:
        die("时间格式不对：%s（写秒数或 分:秒，比如 75.5 或 1:15.5）" % s)


def stem(path):
    return os.path.splitext(os.path.basename(path))[0]


def beside(path, suffix):
    return os.path.join(os.path.dirname(os.path.abspath(path)), stem(path) + suffix)


class Media:
    def __init__(self, path):
        if not os.path.isfile(path):
            die("文件不存在：" + path)
        self.path = os.path.abspath(path)
        _, out, _ = run(["ffprobe", "-v", "error", "-print_format", "json",
                         "-show_format", "-show_streams", path])
        info = json.loads(out or "{}")
        streams = info.get("streams", [])
        self.v = next((s for s in streams if s.get("codec_type") == "video"
                       and not s.get("disposition", {}).get("attached_pic")), None)
        self.a = next((s for s in streams if s.get("codec_type") == "audio"), None)
        fmt = info.get("format", {})
        self.format = fmt.get("format_name", "")
        v = self.v or {}
        self.duration = float(fmt.get("duration") or 0) or float(v.get("duration") or 0)
        self.width = int(v.get("width") or 0)
        self.height = int(v.get("height") or 0)
        self.rate_str = next((r for r in (v.get("avg_frame_rate"), v.get("r_frame_rate"))
                              if ratio(r) > 0), "30")
        self.fps = ratio(self.rate_str)
        ext = os.path.splitext(path)[1].lower()
        self.is_image = bool(self.v) and (ext in IMAGE_EXT or bool(re.search(r"image2|_pipe", self.format)))

    def need_video(self):
        if not self.v:
            die("没有画面：" + self.path)

    def no_image(self, cmd):
        if self.is_image:
            die("%s 只能用于视频。图片请用 frame、grid、compare。" % cmd)

    def safe_t(self, t):
        """别 seek 到片尾之外，否则截不到帧"""
        if self.duration:
            t = min(t, max(self.duration - 2.0 / (self.fps or 30), 0))
        return max(t, 0.0)


# ---------------------------------------------------------------- 文字标注

FONT_CJK = [
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/STHeiti Light.ttc",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/wenquanyi/wqy-microhei/wqy-microhei.ttc",
]
FONT_LATIN = [
    "/System/Library/Fonts/Helvetica.ttc",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
]
_WIN_FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
FONT_CJK += [os.path.join(_WIN_FONTS, f) for f in ("msyh.ttc", "simhei.ttf", "simsun.ttc")]
FONT_LATIN += [os.path.join(_WIN_FONTS, "arial.ttf")]


def find_font():
    """返回 (字体路径, 是否支持中文)；找不到返回 (None, False)"""
    if "font" in _cache:
        return _cache["font"]
    found = (None, False)
    for p in FONT_CJK:
        if os.path.isfile(p):
            found = (p, True)
            break
    if found[0] is None and shutil.which("fc-list"):
        _, out, _ = run(["fc-list", ":lang=zh", "file"], check=False)
        files = sorted({ln.split(":")[0].strip() for ln in out.splitlines() if ln.strip()})
        files = [f for f in files if os.path.isfile(f)
                 and f.lower().endswith((".ttf", ".ttc", ".otf"))]
        files.sort(key=lambda f: (0 if re.search(r"sans|hei", f, re.I) else 1, f))
        if files:
            found = (files[0], True)
    if found[0] is None:
        for p in FONT_LATIN:
            if os.path.isfile(p):
                found = (p, False)
                break
    _cache["font"] = found
    return found


def text_ffmpeg():
    """只给需要文字的步骤选择 FFmpeg。探测和渲染用同一个可执行文件。"""
    if "text_ffmpeg" in _cache:
        return _cache["text_ffmpeg"]
    candidates = ["ffmpeg", "ffmpeg-full"]
    # 主程序、编解码工具和文字标注可来自不同安装，优先使用用户指定的标注程序。
    override = os.environ.get("MEDIA_QA_TEXT_FFMPEG")
    if override:
        candidates.insert(0, override)
    if sys.platform == "darwin":
        candidates += ["/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg",
                       "/usr/local/opt/ffmpeg-full/bin/ffmpeg",
                       "/Applications/快学.app/Contents/MacOS/ffmpeg"]
    for candidate in candidates:
        binary = shutil.which(candidate)
        if not binary:
            continue
        try:
            probe = subprocess.run([binary, "-hide_banner", "-filters"], timeout=5,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if probe.returncode == 0 and re.search(rb"^\s*\S+\s+drawtext\s", probe.stdout, re.M):
            _cache["text_ffmpeg"] = os.path.abspath(binary)
            return _cache["text_ffmpeg"]
    _cache["text_ffmpeg"] = None
    return None


class Labeler:
    """生成 drawtext 滤镜。字体和文字都放进临时目录，滤镜里只写相对文件名，
    ffmpeg 在这个目录里运行（cwd=workdir）：绕开 ffmpeg 的转义规则和 Windows 盘符里的冒号。"""

    def __init__(self, workdir):
        self.workdir, self.n, self.font, self.cjk = workdir, 0, None, False
        self.ffmpeg = FF
        binary = text_ffmpeg()
        if not binary:
            return
        path, cjk = find_font()
        if not path:
            return
        name = "font" + os.path.splitext(path)[1].lower()
        link = os.path.join(workdir, name)
        try:
            os.symlink(path, link)
        except (OSError, NotImplementedError, AttributeError):
            try:
                shutil.copyfile(path, link)
            except OSError:
                return
        self.font, self.cjk = name, cjk
        self.ffmpeg = [binary] + FF[1:]

    def __call__(self, text, x=10, y=10, size=24, fallback=None):
        if not self.font or not text:
            return None
        if not self.cjk and not text.isascii():
            if not fallback:
                return None
            text = fallback
        self.n += 1
        tf = "label%d.txt" % self.n
        with open(os.path.join(self.workdir, tf), "w", encoding="utf-8") as fh:
            fh.write(text)
        opts = ["fontfile=" + self.font, "textfile=" + tf, "expansion=none",
                "x=%s" % x, "y=%s" % y, "fontsize=%d" % size, "fontcolor=white",
                "box=1", "boxcolor=black@0.62", "boxborderw=%d" % max(4, size // 5)]
        return "drawtext=" + ":".join(opts)


# ---------------------------------------------------------------- 截帧与联系表

def grab(media, t, out_png, width=None, filters=None, cwd=None, ffmpeg=FF):
    out_png = os.path.abspath(out_png)
    vf = ["scale=%d:-2" % width] if width else []
    vf += [f for f in (filters or []) if f]
    attempts = [None] if media.is_image else [media.safe_t(t), media.safe_t(t - 0.5)]
    for attempt_t in attempts:
        cmd = list(ffmpeg) + (["-ss", "%.3f" % attempt_t] if attempt_t is not None else [])
        cmd += ["-i", media.path, "-frames:v", "1"]
        if vf:
            cmd += ["-vf", ",".join(vf)]
        run(cmd + [out_png], cwd=cwd)
        if os.path.isfile(out_png) and os.path.getsize(out_png) > 0:
            return True
    die("截不到画面：%s%s" % (media.path, "" if media.is_image else "（%s 处）" % tc(t)))


def contact_sheet(media, items, out_path, cols, width, workdir, label):
    """items: [(时间, 左上角文字)] -> 一张网格图"""
    size = max(14, width // 22)
    for i, (t, text) in enumerate(items):
        grab(media, t, os.path.join(workdir, "f_%04d.png" % i), width,
             [label(text, 6, 6, size)], cwd=workdir, ffmpeg=label.ffmpeg)
    cols = max(1, min(cols, len(items)))
    rows = int(math.ceil(len(items) / float(cols)))
    run(FF + ["-start_number", "0", "-framerate", "1", "-i", "f_%04d.png",
              "-vf", "tile=%dx%d:padding=6:margin=6:color=0x1e1e1e" % (cols, rows),
              "-frames:v", "1", "-q:v", "3", os.path.abspath(out_path)], cwd=workdir)


# ---------------------------------------------------------------- shots

def cmd_shots(a):
    m = Media(a.video)
    m.need_video()
    m.no_image("shots")
    if not m.duration:
        die("读不到时长：" + a.video)
    outdir = os.path.abspath(a.outdir) if a.outdir else beside(a.video, "_shots")
    os.makedirs(outdir, exist_ok=True)
    note("正在找镜头切点……")
    _, _, err = run(FF + ["-i", a.video, "-an", "-sn", "-dn", "-vf",
                          "scale=320:-2,select='gt(scene,%s)',showinfo" % a.threshold,
                          "-f", "null", "-"])
    cuts = sorted(float(x) for x in re.findall(r"pts_time:\s*([0-9.]+)", err))
    bounds = [0.0]
    for t in cuts:
        if t - bounds[-1] >= a.min_shot and m.duration - t >= a.min_shot:
            bounds.append(t)
    bounds.append(m.duration)
    shots = list(zip(bounds[:-1], bounds[1:]))

    per = max(1, a.per_shot)
    items = []
    for i, (s, e) in enumerate(shots, 1):
        for k in range(per):
            tag = "#%02d  %s-%s" % (i, tc(s), tc(e))
            if per > 1:
                tag += "  %d/%d" % (k + 1, per)
            items.append((s + (e - s) * (k + 0.5) / per, tag))

    page = max(1, a.cols * a.rows)
    sheets = []
    for p in range(0, len(items), page):
        out = os.path.join(outdir, "shots_%02d.jpg" % (p // page + 1))
        with tempfile.TemporaryDirectory() as td:
            contact_sheet(m, items[p:p + page], out, a.cols, a.width, td, Labeler(td))
        sheets.append(os.path.basename(out))

    lens = [e - s for s, e in shots]
    lines = [
        "# 参考拆解表：%s" % os.path.basename(a.video),
        "",
        "- 时长 %s，%d 个镜头，平均 %.1f 秒/镜头（最短 %.1fs，最长 %.1fs）；%s"
        % (tc(m.duration), len(shots), sum(lens) / len(lens), min(lens), max(lens),
           "有音轨" if m.a else "没有音轨"),
        "- 联系表：%s（每格左上角是镜头号和起止时间）" % "、".join(sheets),
        "- 切点按画面突变检测：叠化、慢转场可能漏切，闪白、爆闪可能多切。对照联系表人工修正。",
        "",
        "| # | 起止 | 时长 | 景别 | 运镜 | 主体与动作 | 声音 | 节奏/情绪 | 超越点 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for i, (s, e) in enumerate(shots, 1):
        lines.append("| %02d | %s–%s | %.1fs |  |  |  |  |  |  |" % (i, tc(s), tc(e), e - s))
    md_path = os.path.join(outdir, "shots.md")
    if os.path.exists(md_path):
        md_path = os.path.join(outdir, "shots_auto.md")
        note("shots.md 已存在，没有覆盖，新表写到 shots_auto.md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    with open(os.path.join(outdir, "shots.json"), "w", encoding="utf-8") as fh:
        json.dump({"video": os.path.abspath(a.video), "duration": round(m.duration, 3),
                   "shots": [{"index": i, "start": round(s, 3), "end": round(e, 3),
                              "duration": round(e - s, 3)}
                             for i, (s, e) in enumerate(shots, 1)]},
                  fh, ensure_ascii=False, indent=1)
    print("%d 个镜头，平均 %.1f 秒。输出在 %s：" % (len(shots), sum(lens) / len(lens), outdir))
    print("  " + "、".join(sheets + [os.path.basename(md_path), "shots.json"]))


# ---------------------------------------------------------------- sheet

def cmd_sheet(a):
    m = Media(a.video)
    m.need_video()
    m.no_image("sheet")
    start = parse_t(a.from_) if a.from_ else 0.0
    end = parse_t(a.to) if a.to else m.duration
    if m.duration:
        end = min(end, m.duration)
    if end <= start:
        die("时间范围不对：%s 到 %s" % (tc(start), tc(end)))
    n = max(1, a.n)
    items = [(start + (end - start) * (i + 0.5) / n,
              "#%02d  %s" % (i + 1, tc(start + (end - start) * (i + 0.5) / n)))
             for i in range(n)]
    out = os.path.abspath(a.output) if a.output else beside(a.video, "_sheet.jpg")
    with tempfile.TemporaryDirectory() as td:
        contact_sheet(m, items, out, a.cols, a.width, td, Labeler(td))
    print("联系表：" + out)


# ---------------------------------------------------------------- frame

def cmd_frame(a):
    m = Media(a.video)
    m.need_video()
    if m.is_image:
        t = 0.0
        out = os.path.abspath(a.output) if a.output else beside(a.video, "_marked.png")
    else:
        if a.t is None:
            die("视频要用 --t 指定时间（秒或 分:秒）")
        t = parse_t(a.t)
        if m.duration and t > m.duration:
            die("时间 %s 超出片长 %s" % (tc(t), tc(m.duration)))
        out = os.path.abspath(a.output) if a.output else beside(a.video, "_t%.1fs.png" % t)
    W, H = m.width, m.height
    filters, boxes = [], []
    for b in a.box or []:
        try:
            x, y, w, h = [int(round(float(v))) for v in b.split(",")]
        except ValueError:
            die("--box 要写成 x,y,宽,高（原图或原视频的像素），比如 820,300,160,220")
        boxes.append((x, y, w, h))
        t_px = max(2, W // 400)
        # 外圈黑、内圈红：红色背景（朱红衣袍、火光）上也看得见
        filters.append("drawbox=x=%d:y=%d:w=%d:h=%d:color=black@0.85:t=%d"
                       % (x - t_px, y - t_px, w + 2 * t_px, h + 2 * t_px, t_px))
        filters.append("drawbox=x=%d:y=%d:w=%d:h=%d:color=red@0.95:t=%d" % (x, y, w, h, t_px))
    with tempfile.TemporaryDirectory() as td:
        lab = Labeler(td)
        size = max(18, H // 28)
        if a.label:
            if boxes:
                bx, by, bw, bh = boxes[0]
                ly = by - size - 16 if by - size - 16 >= 0 else by + bh + 12
                ly = min(ly, max(H - size - 12, 0))
                lx = "'min(%d,w-text_w-12)'" % max(bx, 0)
            else:
                lx, ly = 12, 12
            f = lab(a.label, lx, ly, size)
            if f:
                filters.append(f)
            else:
                note("提示：没找到能写中文的字体或 drawtext，标注文字没画上（框还在）。")
        if not m.is_image:
            filters.append(lab(tc(t), 12, "h-th-14", max(14, size * 2 // 3)))
        grab(m, t, out, None, filters, cwd=td, ffmpeg=lab.ffmpeg)
    print("截帧：" + out)


# ---------------------------------------------------------------- compare

def mean_stats(m, start=None, dur=None, sample_fps=None):
    """平均亮度、平均饱和度（0–1）"""
    st = analyze(m, start, dur, sample_fps=sample_fps, audio=False)
    n = max(len(st["YAVG"]), 1)
    return sum(st["YAVG"]) / n / 255.0, sum(st["SATAVG"]) / n / 181.0


def report_stats(names, stats):
    """提醒"鲜艳陷阱"：更鲜艳、更亮的一边第一眼总显得更好"""
    (lb, ls), (rb, rs) = stats
    print("画面统计：亮度 %s %.0f%% / %s %.0f%%；饱和度 %s %.0f%% / %s %.0f%%"
          % (names[0], lb * 100, names[1], rb * 100, names[0], ls * 100, names[1], rs * 100))
    if ls > 0 and abs(rs - ls) / ls > 0.2:
        print("%s比%s%s %.0f%%。更鲜艳的画面第一眼更讨喜（记忆色），比较时先看构图、内容、质感，"
              "别让饱和度替你做判断。" % (names[1], names[0], "鲜艳" if rs > ls else "素",
                                       abs(rs - ls) / ls * 100))
    if abs(rb - lb) > 0.12:
        print("两边亮度差得多，亮的一边容易显得更好，比较时留意。")


def cmd_compare(a):
    r, c = Media(a.ref), Media(a.video)
    r.need_video()
    c.need_video()
    if r.is_image != c.is_image:
        die("一边是图片、一边是视频：先用 frame 从视频里截出对应的画面，再拿两张图比")
    H = a.height - a.height % 2
    if a.names:
        names = [x.strip() for x in a.names.split(",")][:2]
        if len(names) < 2:
            die("--names 要写两个，用逗号隔开，比如 \"v1,v2\"")
        fallbacks = ["A", "B"]
    else:
        names, fallbacks = ["参考", "当前"], ["REF", "NOW"]
    ext = ".png" if c.is_image else ".mp4"
    out = os.path.abspath(a.output) if a.output else beside(a.video, "_vs" + ext)

    def inputs(m, start):
        args = []
        if not m.is_image:
            args = ["-ss", "%.3f" % parse_t(start)] if start else []
            if a.dur:
                args += ["-t", "%.3f" % parse_t(a.dur)]
        return args + ["-i", m.path]

    with tempfile.TemporaryDirectory() as td:
        lab = Labeler(td)
        size = max(16, H // 18)
        chains = []
        for idx in (0, 1):
            pre = ["format=rgb24"] if c.is_image else ["fps=%s" % c.rate_str, "format=yuv420p"]
            f = ["scale=-2:%d" % H, "setsar=1"] + pre + \
                [lab(names[idx], 12, 12, size, fallback=fallbacks[idx])]
            chains.append("[%d:v]%s[v%d]" % (idx, ",".join(x for x in f if x), idx))
        graph = ";".join(chains) + ";[v0][v1]hstack=inputs=2[out]"
        cmd = lab.ffmpeg + inputs(r, a.ref_from) + inputs(c, a.from_) + \
            ["-filter_complex", graph, "-map", "[out]"]
        if c.is_image:
            cmd += ["-frames:v", "1", out]
        else:
            if c.a:
                cmd += ["-map", "1:a:0"]
            elif r.a:
                cmd += ["-map", "0:a:0"]
            if c.a or r.a:
                cmd += ["-c:a", "aac", "-b:a", "160k"]
            cmd += ["-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", out]
            note("正在合成并排对比……")
        run(cmd, cwd=td)
    print("并排对比（左 %s / 右 %s）：%s" % (names[0], names[1], out))

    if c.is_image:
        stats = [mean_stats(r), mean_stats(c)]
    else:
        dur = parse_t(a.dur) if a.dur else None
        stats = [mean_stats(m, parse_t(start) if start else None, dur, sample_fps=4)
                 for m, start in ((r, a.ref_from), (c, a.from_))]
    report_stats(names, stats)
    if not c.is_image and (c.a or r.a):
        print("声音用的是%s的。要公平比较两边的声音，用 ab 子命令先对齐响度。"
              % (names[1] if c.a else names[0]))


# ---------------------------------------------------------------- grid

def number_filter(number, size):
    """没有 drawtext 或字体时，用 drawbox 在深色底上画出原编号。"""
    digits = [
        ("111", "101", "101", "101", "111"),
        ("010", "110", "010", "010", "111"),
        ("111", "001", "111", "100", "111"),
        ("111", "001", "111", "001", "111"),
        ("101", "101", "111", "001", "001"),
        ("111", "100", "111", "001", "111"),
        ("111", "100", "111", "101", "111"),
        ("111", "001", "010", "010", "010"),
        ("111", "101", "111", "101", "111"),
        ("111", "101", "111", "001", "111"),
    ]
    unit = max(2, round(size / 5))
    width = (4 * len(number) + 1) * unit
    boxes = ["drawbox=4:4:%d:%d:black@0.75:fill" % (width, 7 * unit)]
    for col, digit in enumerate(number):
        for row, pixels in enumerate(digits[int(digit)]):
            for stroke in re.finditer("1+", pixels):
                x = 4 + (4 * col + 1 + stroke.start()) * unit
                y = 4 + (row + 1) * unit
                boxes.append("drawbox=%d:%d:%d:%d:white:fill" % (x, y, len(stroke[0]) * unit, unit))
    return ",".join(boxes)


def cmd_grid(a):
    files = [Media(p) for p in a.files]
    if len(files) < 2:
        die("grid 至少要两个文件")
    for m in files:
        m.need_video()
    names = [x.strip() for x in a.names.split(",")] if a.names else []
    names += [stem(m.path) for m in files[len(names):]]
    W = a.width - a.width % 2
    aspect = max((m.height / float(m.width)) if m.width else 0.5625 for m in files)
    Hb = int(round(W * aspect))
    Hb -= Hb % 2
    t = parse_t(a.t) if a.t else None
    out = os.path.abspath(a.output) if a.output else beside(files[0].path, "_grid.jpg")
    with tempfile.TemporaryDirectory() as td:
        lab = Labeler(td)
        size = max(16, W // 20)
        fit = ("scale=%d:%d:force_original_aspect_ratio=decrease,"
               "pad=%d:%d:(ow-iw)/2:(oh-ih)/2:color=0x1e1e1e,setsar=1,"
               # 统一像素格式：混着 png(rgba)/jpg 时，格式一变 tile 会被重置，只剩最后一格
               "format=rgb24" % (W, Hb, W, Hb))
        for i, (m, name) in enumerate(zip(files, names)):
            at = t if t is not None else min(1.0, m.duration / 2.0)
            # 缺缩略图的候选会被跳过，表中编号可能不连续。
            prefix = re.match(r"^#?([0-9]{1,3})(?:\s|$)", name)
            number = prefix.group(1) if prefix else str(i + 1)
            label = lab(name, 8, 8, size, fallback="#" + number)
            grab(m, at, os.path.join(td, "f_%04d.png" % i), None,
                 [fit, label or number_filter(number, size)], cwd=td, ffmpeg=lab.ffmpeg)
        cols = max(1, min(a.cols or min(len(files), 4), len(files)))
        rows = int(math.ceil(len(files) / float(cols)))
        run(FF + ["-start_number", "0", "-framerate", "1", "-i", "f_%04d.png",
                  "-vf", "tile=%dx%d:padding=8:margin=8:color=0x1e1e1e" % (cols, rows),
                  "-frames:v", "1", "-q:v", "2", out], cwd=td)
    print("对比图（%d 个版本）：%s" % (len(files), out))


# ---------------------------------------------------------------- ab

def loudness(path):
    _, _, err = run(FF + ["-i", path, "-vn", "-sn", "-dn",
                          "-af", "ebur128=peak=true:framelog=verbose", "-f", "null", "-"])

    def last(pattern):
        vals = re.findall(pattern, err)
        return float(vals[-1]) if vals else None

    return {"I": last(r"\bI:\s*(-?inf|-?[0-9.]+)\s*LUFS"),
            "LRA": last(r"\bLRA:\s*(-?[0-9.]+)\s*LU\b"),
            "peak": last(r"\bPeak:\s*(-?inf|-?[0-9.]+)\s*dBFS")}


def cmd_ab(a):
    files = [Media(a.a), Media(a.b)]
    for m in files:
        if not m.a:
            die("没有声音：" + m.path)
    levels = [loudness(m.path) for m in files]
    for m, lv in zip(files, levels):
        if lv["I"] is None or math.isinf(lv["I"]):
            die("量不出响度（可能整段静音）：" + m.path)
    target = min(lv["I"] for lv in levels)      # 只把响的那个调小，不会削波
    outdir = os.path.abspath(a.outdir or os.path.dirname(os.path.abspath(a.b)))
    os.makedirs(outdir, exist_ok=True)
    print("| | 文件 | 原响度 | 调整 | 对齐后的文件 |")
    print("|---|---|---|---|---|")
    for tag, m, lv in zip("AB", files, levels):
        gain = target - lv["I"]
        out = os.path.join(outdir, "%s_%s_matched.wav" % (stem(m.path), tag))
        run(FF + ["-i", m.path, "-vn", "-sn", "-dn", "-af", "volume=%.2fdB" % gain,
                  "-c:a", "pcm_s16le", "-ar", "48000", out])
        print("| %s | %s | %.1f LUFS | %+.1f dB | %s |"
              % (tag, os.path.basename(m.path), lv["I"], gain, out))
    diff = levels[1]["I"] - levels[0]["I"]
    if abs(diff) >= 1.0:
        print("\n原本 %s 比 %s 响 %.1f LU。不对齐直接比，耳朵会偏向响的那一版。"
              % ("B" if diff > 0 else "A", "A" if diff > 0 else "B", abs(diff)))
    else:
        print("\n两版原本就差不多响（相差 %.1f LU），可以直接比。" % abs(diff))


# ---------------------------------------------------------------- check

def moov_before_mdat(path):
    """MP4/MOV：moov 在 mdat 前面 = 支持边下边播。返回 True/False/None(判断不了)"""
    try:
        total = os.path.getsize(path)
        with open(path, "rb") as fh:
            pos = 0
            while pos + 8 <= total:
                fh.seek(pos)
                head = fh.read(8)
                size, kind = int.from_bytes(head[:4], "big"), head[4:8]
                if size == 1:
                    size = int.from_bytes(fh.read(8), "big")
                elif size == 0:
                    size = total - pos
                if kind == b"moov":
                    return True
                if kind == b"mdat":
                    return False
                if size < 8:
                    return None
                pos += size
    except OSError:
        return None
    return None


def pair_events(err, start_pat, end_pat, duration):
    starts = [float(x) for x in re.findall(start_pat, err)]
    ends = [float(x) for x in re.findall(end_pat, err)]
    segs = []
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else duration
        segs.append((s, e))
    return segs


STAT_KEYS = ("YDIF", "YAVG", "SATAVG")


def analyze(m, start=None, dur=None, sample_fps=None, audio=True):
    """一次解码：画面缩到 640 宽后测黑场 + 逐帧统计
    YDIF=和上一帧的平均亮度差（0–255），YAVG=平均亮度，SATAVG=平均饱和度；
    有声音时顺带测响度、真峰值、静音段。"""
    cmd = list(FF)
    if start:
        cmd += ["-ss", "%.3f" % start]
    if dur:
        cmd += ["-t", "%.3f" % dur]
    cmd += ["-i", m.path, "-sn", "-dn"]
    if m.v:
        vf = ["scale=640:-2"] + (["fps=%g" % sample_fps] if sample_fps else [])
        vf += ["blackdetect=d=0.1:pix_th=0.10", "signalstats"]
        vf += ["metadata=mode=print:key=lavfi.signalstats.%s" % k for k in STAT_KEYS]
        cmd += ["-vf", ",".join(vf)]
    else:
        cmd += ["-vn"]
    if m.a and audio:
        cmd += ["-af", "ebur128=peak=true:framelog=verbose,silencedetect=n=-50dB:d=1"]
    else:
        cmd += ["-an"]
    _, _, err = run(cmd + ["-f", "null", "-"])
    res = {"err": err, "black": [(float(s), float(e)) for s, e in re.findall(
        r"black_start:\s*([0-9.]+)\s+black_end:\s*([0-9.]+)", err)]}
    for k in STAT_KEYS:
        res[k] = [float(x) for x in re.findall(r"lavfi\.signalstats\.%s=([0-9.]+)" % k, err)]
    return res


def still_runs(ydif, fps, thr=0.025, min_sec=0.5):
    """连续 min_sec 秒以上几乎没变化（YDIF<thr）的段落 = 画面冻住"""
    segs, start = [], None
    for i, v in enumerate(list(ydif[1:]) + [1e9], 1):
        if v < thr:
            if start is None:
                start = i
        else:
            if start is not None and (i - start) / fps >= min_sec:
                segs.append((max(start - 1, 0) / fps, i / fps))
            start = None
    return segs


def dup_frames(ydif, skip, reach=3):
    """重复帧：自己几乎没变，但前后几帧明显在动（真·慢速运镜不会被误判）。
    返回 (重复帧的序号列表, 参与统计的帧数)"""
    n, dups, base = len(ydif), [], 0
    for i in range(1, n):
        if i in skip:
            continue
        base += 1
        v = ydif[i]
        if v >= 0.1:
            continue
        near = [ydif[j] for j in range(max(1, i - reach), min(n, i + reach + 1)) if j != i]
        peak = max(near) if near else 0.0
        if peak >= 0.4 and v < 0.25 * peak:
            dups.append(i)
    return dups, base


def clusters(idx, fps, gap_sec=0.5, min_sec=0.3):
    """把重复帧序号聚成时间段，返回 [(开始秒, 结束秒, 段内重复比例)]"""
    out, group = [], []
    for i in idx + [None]:
        if i is not None and group and (i - group[-1]) / fps <= gap_sec:
            group.append(i)
            continue
        if group:
            span = group[-1] - group[0] + 1
            if span / fps >= min_sec:
                out.append((group[0] / fps, (group[-1] + 1) / fps, len(group) / float(span)))
        group = [i] if i is not None else []
    return out


def fmt_segs(segs, limit=6):
    txt = "、".join("%s–%s" % (tc(s), tc(e)) for s, e in segs[:limit])
    return txt + ("…（共 %d 段）" % len(segs) if len(segs) > limit else "")


def cmd_check(a):
    m = Media(a.video)
    if m.is_image:
        check_image(m, a)
    rows = []

    def add(level, item, detail):
        rows.append((level, item, detail))

    dur = m.duration
    # ---- 规格
    if m.v:
        size_txt = "%d×%d" % (m.width, m.height)
        if a.size:
            want = a.size.lower().replace("×", "x")
            ok = want == "%dx%d" % (m.width, m.height)
            add("PASS" if ok else "FAIL", "分辨率", "%s（要求 %s）" % (size_txt, want))
        else:
            add("INFO", "分辨率", size_txt)
        if a.fps:
            ok = abs(m.fps - a.fps) < 0.05
            add("PASS" if ok else "FAIL", "帧率", "%.3g fps（要求 %g）" % (m.fps, a.fps))
        else:
            add("INFO", "帧率", "%.3g fps" % m.fps)
        rf = ratio(m.v.get("r_frame_rate"))
        if rf and m.fps and abs(rf - m.fps) > 0.5:
            add("WARN", "可变帧率", "标称 %.3g fps，平均 %.3g fps，部分播放器和平台会卡或音画不同步" % (rf, m.fps))
        codec, pix = m.v.get("codec_name", "?"), m.v.get("pix_fmt", "?")
        add("PASS" if codec in ("h264", "hevc") else "WARN", "视频编码",
            codec if codec in ("h264", "hevc") else "%s（发社交平台建议 H.264）" % codec)
        add("PASS" if pix == "yuv420p" else "WARN", "像素格式",
            pix if pix == "yuv420p" else "%s（建议 yuv420p，否则有的平台和播放器颜色不对或放不了）" % pix)
    else:
        add("FAIL", "视频流", "没有视频画面")
    dur_txt = tc(dur)
    if a.min_sec and dur < a.min_sec:
        add("FAIL", "时长", "%s（要求至少 %s）" % (dur_txt, tc(a.min_sec)))
    elif a.max_sec and dur > a.max_sec:
        add("FAIL", "时长", "%s（要求最多 %s）" % (dur_txt, tc(a.max_sec)))
    else:
        add("PASS" if (a.min_sec or a.max_sec) else "INFO", "时长", dur_txt)
    if m.a:
        ac, sr = m.a.get("codec_name", "?"), int(m.a.get("sample_rate") or 0)
        add("PASS" if ac == "aac" else "WARN", "音频编码", ac if ac == "aac" else "%s（建议 AAC）" % ac)
        if sr not in (44100, 48000):
            add("WARN", "采样率", "%d Hz（建议 48000）" % sr)
        if m.v and m.a.get("duration") and m.v.get("duration"):
            gap = float(m.a["duration"]) - float(m.v["duration"])
            if abs(gap) > 0.25:
                add("WARN", "音画长度", "声音比画面%s %.2f 秒" % ("长" if gap > 0 else "短", abs(gap)))
    else:
        add("WARN", "声音", "没有音轨（如果是刻意的可以忽略）")
    if re.search(r"mp4|mov|m4v", m.format):
        first = moov_before_mdat(m.path)
        if first is False:
            add("WARN", "faststart", "索引在文件末尾，网页上要整段下载才能播；编码时加 -movflags +faststart")
        elif first:
            add("PASS", "faststart", "可以边下边播")

    # ---- 逐帧分析（一次解码同时做画面和声音）
    note("正在逐帧分析（大约需要片长的几分之一）……")
    st = analyze(m)
    err = st["err"]
    fps = m.fps or 30.0

    if m.v:
        black = st["black"]
        edge = [b for b in black if (b[0] < 0.05 or b[1] > dur - 0.1) and b[1] - b[0] <= 2.0]
        mid = [b for b in black if b not in edge]
        if mid:
            add("WARN", "黑场", "片中黑场 %s" % fmt_segs(mid))
        elif edge:
            add("INFO", "黑场", "只在片头/片尾 %s（淡入淡出可忽略）" % fmt_segs(edge))
        else:
            add("PASS", "黑场", "没有")
        ydif = st["YDIF"]
        freeze = [f for f in still_runs(ydif, fps)
                  if not any(b[0] - 0.1 <= f[0] and f[1] <= b[1] + 0.1 for b in black)]
        if freeze:
            add("WARN", "画面冻住", "%s（刻意定格可忽略，否则是渲染或剪辑出错）" % fmt_segs(freeze))
        else:
            add("PASS", "画面冻住", "没有")
        skip = set()
        for s, e in black + freeze:
            skip.update(range(int(s * fps), int(math.ceil(e * fps)) + 1))
        dups, base = dup_frames(ydif, skip)
        share = len(dups) / float(max(base, 1))
        bad = [c for c in clusters(dups, fps) if c[2] >= 0.2]
        if share > 0.05 or bad:
            where = "、".join("%s–%s（约 %.0f fps）" % (tc(s), tc(e), fps * (1 - r))
                             for s, e, r in bad[:5]) or "零散分布"
            add("WARN", "重复帧", "约 %.0f%% 的帧是上一帧的重复（不算黑场和定格），集中在 %s，动作会一顿一顿。"
                "常见原因：实时录屏掉帧、渲染帧率和合成帧率不一致、运动太慢被编码器吃掉"
                % (share * 100, where))
        else:
            add("PASS", "重复帧", "约 %.1f%%" % (share * 100))
        if st["YAVG"]:
            bright = sum(st["YAVG"]) / len(st["YAVG"]) / 255.0
            sat = sum(st["SATAVG"]) / len(st["SATAVG"]) / 181.0 if st["SATAVG"] else 0
            add("INFO", "亮度/饱和度", "平均亮度 %.0f%%，平均饱和度 %.0f%%%s（和上一版对比才有意义）"
                % (bright * 100, sat * 100, "，整体偏暗，手机上容易看不清" if bright < 0.18 else ""))
    if m.a:
        vals = re.findall(r"\bI:\s*(-?inf|-?[0-9.]+)\s*LUFS", err)
        peaks = re.findall(r"\bPeak:\s*(-?inf|-?[0-9.]+)\s*dBFS", err)
        loud = float(vals[-1]) if vals else None
        peak = float(peaks[-1]) if peaks else None
        silence = pair_events(err, r"silence_start:\s*(-?[0-9.]+)", r"silence_end:\s*([0-9.]+)", dur)
        if loud is None or math.isinf(loud):
            add("FAIL", "响度", "整段几乎没声音")
        else:
            off = loud - a.lufs
            add("PASS" if abs(off) <= 2 else "WARN", "响度",
                "%.1f LUFS（目标 %g±2%s）" % (loud, a.lufs,
                                           "" if abs(off) <= 2 else "，偏%s" % ("响" if off > 0 else "轻")))
        if peak is not None and not math.isinf(peak):
            add("PASS" if peak <= -1.0 else "WARN", "真峰值",
                "%.1f dBTP%s" % (peak, "" if peak <= -1.0 else "（超过 -1，平台转码后可能破音；末端加限幅）"))
        if silence and not (loud is None or math.isinf(loud)):
            add("WARN", "静音段", "%s（刻意留白可忽略）" % fmt_segs(silence))

    emit_report(m, rows, a.output)


def emit_report(m, rows, output=None):
    icon = {"PASS": "✅", "WARN": "⚠️", "FAIL": "❌", "INFO": "ℹ️"}
    nf = sum(1 for r in rows if r[0] == "FAIL")
    nw = sum(1 for r in rows if r[0] == "WARN")
    report = ["# 技术验收报告：%s" % os.path.basename(m.path), "",
              "| 结果 | 项目 | 详情 |", "|---|---|---|"]
    report += ["| %s | %s | %s |" % (icon[lv], item, detail) for lv, item, detail in rows]
    report += ["", "**结论：FAIL %d 项，WARN %d 项。** FAIL 必须先修；WARN 逐条确认是不是刻意的。" % (nf, nw)]
    text = "\n".join(report)
    print(text)
    if output:
        with open(output, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    sys.exit(1 if nf else 0)


def check_image(m, a):
    rows = []
    size_txt = "%d×%d" % (m.width, m.height)
    if a.size:
        want = a.size.lower().replace("×", "x")
        ok = want == "%dx%d" % (m.width, m.height)
        rows.append(("PASS" if ok else "FAIL", "尺寸", "%s（要求 %s）" % (size_txt, want)))
    else:
        rows.append(("INFO", "尺寸", size_txt))
    g = math.gcd(m.width, m.height) or 1
    rows.append(("INFO", "宽高比", "%d:%d" % (m.width // g, m.height // g)))
    pix = m.v.get("pix_fmt", "?")
    rows.append(("INFO", "格式", "%s，%s" % (m.v.get("codec_name", "?"), pix)))
    if re.match(r"(rgba|bgra|argb|abgr|yuva|gbrap|ya8|ya16)", pix):
        rows.append(("INFO", "透明通道", "有（%s）。有的平台会把透明处填成黑色或白色，上传前确认" % pix))
    bright, sat = mean_stats(m)
    rows.append(("INFO", "亮度/饱和度", "平均亮度 %.0f%%，平均饱和度 %.0f%%（和上一版对比才有意义）"
                 % (bright * 100, sat * 100)))
    emit_report(m, rows, a.output)


# ---------------------------------------------------------------- 入口

def main():
    p = argparse.ArgumentParser(
        description="创作验收工具：视频、图片、声音都能用（依赖 ffmpeg / ffprobe）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="例子" + __doc__.split("例子", 1)[1])
    sub = p.add_subparsers(dest="cmd")

    s = sub.add_parser("shots", help="拆镜头：切点、代表帧联系表、拆解表骨架")
    s.add_argument("video")
    s.add_argument("-o", "--outdir", help="输出目录（默认：视频旁边的 <名字>_shots/）")
    s.add_argument("--threshold", type=float, default=0.3, help="切点灵敏度，越小切得越多（默认 0.3）")
    s.add_argument("--min-shot", type=float, default=0.5, help="短于这个秒数的镜头并入前一个（默认 0.5）")
    s.add_argument("--per-shot", type=int, default=1, help="每个镜头截几帧（运镜多的参考用 3）")
    s.add_argument("--cols", type=int, default=4)
    s.add_argument("--rows", type=int, default=4, help="每张联系表 cols×rows 格，超出自动分页")
    s.add_argument("--width", type=int, default=400, help="每格宽度（像素）")
    s.set_defaults(func=cmd_shots)

    s = sub.add_parser("sheet", help="视频联系表：均匀抽帧拼图")
    s.add_argument("video")
    s.add_argument("-n", type=int, default=16, help="抽几帧（默认 16）")
    s.add_argument("--cols", type=int, default=4)
    s.add_argument("--width", type=int, default=480)
    s.add_argument("--from", dest="from_", help="从哪开始（秒或 分:秒）")
    s.add_argument("--to", help="到哪结束")
    s.add_argument("-o", "--output")
    s.set_defaults(func=cmd_sheet)

    s = sub.add_parser("frame", help="截帧标注：给视频的一帧或一张图片画框写字")
    s.add_argument("video", help="视频或图片")
    s.add_argument("--t", help="视频的时间（秒或 分:秒）；图片不用写")
    s.add_argument("--box", action="append", help="x,y,宽,高（原图或原视频的像素），可写多个")
    s.add_argument("--label", help="标注文字，比如 \"剑穗穿模\"")
    s.add_argument("-o", "--output")
    s.set_defaults(func=cmd_frame)

    s = sub.add_parser("compare", help="两版并排：图片对图片、视频对视频，并报亮度和饱和度差")
    s.add_argument("ref", help="左边：参考或旧版")
    s.add_argument("video", help="右边：当前版本")
    s.add_argument("--names", help="左右两边的标签，用逗号隔开（默认 参考,当前）")
    s.add_argument("--ref-from", help="参考从哪开始")
    s.add_argument("--from", dest="from_", help="当前版本从哪开始")
    s.add_argument("--dur", help="只比这么长")
    s.add_argument("--height", type=int, default=540, help="每边高度（默认 540）")
    s.add_argument("-o", "--output")
    s.set_defaults(func=cmd_compare)

    s = sub.add_parser("grid", help="多版本对比图：几张图或几段视频的同一时刻拼成一张")
    s.add_argument("files", nargs="+", help="两个以上的图片或视频")
    s.add_argument("--names", help="每个版本的标签，用逗号隔开（默认用文件名）")
    s.add_argument("--cols", type=int, help="每行几个（默认最多 4 个）")
    s.add_argument("--width", type=int, default=600, help="每格宽度（默认 600）")
    s.add_argument("--t", help="视频取哪一时刻（默认第 1 秒）")
    s.add_argument("-o", "--output", help="输出图片（默认：第一个文件旁边的 <名字>_grid.jpg）")
    s.set_defaults(func=cmd_grid)

    s = sub.add_parser("ab", help="响度对齐：两段声音调到一样响再比")
    s.add_argument("a")
    s.add_argument("b")
    s.add_argument("-o", "--outdir", help="输出目录（默认和 b 同目录）")
    s.set_defaults(func=cmd_ab)

    s = sub.add_parser("check", help="技术验收报告（视频、音频、图片）")
    s.add_argument("video", help="视频、音频或图片")
    s.add_argument("--size", help="要求的分辨率，比如 1920x1080")
    s.add_argument("--fps", type=float, help="要求的帧率")
    s.add_argument("--min-sec", type=float, help="最短时长（秒）")
    s.add_argument("--max-sec", type=float, help="最长时长（秒）")
    s.add_argument("--lufs", type=float, default=-14.0, help="目标响度（默认 -14 LUFS）")
    s.add_argument("-o", "--output", help="报告另存为 .md")
    s.set_defaults(func=cmd_check)

    a = p.parse_args()
    if not getattr(a, "func", None):
        p.print_help()
        sys.exit(1)
    need_tools()
    try:
        a.func(a)
    except BrokenPipeError:          # 输出被 head 之类提前截断，安静退出
        try:
            sys.stdout = open(os.devnull, "w")
        except OSError:
            pass
        sys.exit(0)


if __name__ == "__main__":
    main()
