#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""asset_search.py —— 素材侦察：去开放素材库搜候选，出编号对比图给用户挑，下载选中的并记进素材清单

只用 Python 3.8+ 标准库，需要能上外网；拼对比图要 ffmpeg（交给同目录的 media_qa.py）。
连不上网时会列出各素材站的搜索链接，改用浏览器或网页搜索工具去找。

能直接搜的素材库（都不用注册）
  Poly Haven   HDRI、PBR 贴图、3D 模型，全部 CC0
  ambientCG    PBR 材质、HDRI、少量 3D 模型，全部 CC0
  Openverse    图片、音效、音乐（收录 Wikimedia、Flickr、Freesound、Jamendo 等），授权各不相同
  Sketchfab    能下载的 3D 模型；下载要把自己的 API token 放进环境变量 SKETCHFAB_API_TOKEN
只出搜索链接的（要登录或没有开放接口）：Mixamo、CMU 动捕库、Google Fonts、Pexels、Pixabay、Freesound 网站等

子命令
  search  搜候选：按授权过滤，下缩略图，出编号对比图和候选表
  get     下载选中的编号，记进素材清单
  links   列出各素材站的搜索链接（不联网也能用）

种类 --kind
  image 图片    sfx 音效    music 音乐    audio 声音（不分类）
  hdri 环境光   texture 贴图和材质   model 3D 模型
  只出链接：mocap 动捕   font 字体   video 视频素材

授权 --license
  free（默认）  CC0、公有领域、CC BY（署名后就能商用和修改）
  cc0           只要 CC0 和公有领域，不用署名
  any           不过滤，含 NC（不能商用）、SA（衍生作品要同样授权）、ND（不能改），用之前自己看条款

例子
  python3 asset_search.py search "sunset beach" "golden hour" --kind hdri -o brief/素材候选/天空
  python3 asset_search.py search "sword" --kind model --license cc0 -n 9 -o brief/素材候选/剑
  python3 asset_search.py search "sword whoosh" --kind sfx -o brief/素材候选/挥剑声
  python3 asset_search.py get brief/素材候选/天空 2 --res 2k --to work/素材 --use "镜头 3 的天空"
  python3 asset_search.py links "sword slash" --kind mocap
"""

import argparse
import concurrent.futures
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

VERSION = "1.4.0"
UA = "elidli-think-copy-paste-review-asset-search/" + VERSION   # Poly Haven 要求每个请求带上软件自己的名字
TIMEOUT = 25
HERE = os.path.dirname(os.path.abspath(__file__))
PREVIEW_CAP = 15 * 1024 * 1024                            # 试听文件超过这么大就不下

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


class Manual(Exception):
    """这一步得用户自己在浏览器里做（比如要登录）"""


def _open(url, headers=None, timeout=TIMEOUT):
    h = {"User-Agent": UA}
    if headers:
        h.update(headers)
    return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout)


def fetch(url, headers=None):
    with _open(url, headers) as r:
        return r.read()


def fetch_json(url, headers=None):
    h = {"Accept": "application/json"}
    if headers:
        h.update(headers)
    return json.loads(fetch(url, h).decode("utf-8"))


def download(url, path, headers=None):
    """边下边写，下完整了才改成正式文件名，中途断了不会留下半个文件冒充成品"""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".part"
    size = 0
    try:
        with _open(url, headers) as r, open(tmp, "wb") as f:
            while True:
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                f.write(chunk)
                size += len(chunk)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return size


def why(e):
    if isinstance(e, urllib.error.HTTPError):
        if e.code == 429:
            return "请求太频繁被限流了（HTTP 429），过一两分钟再试"
        if e.code in (401, 403):
            return "被拒绝访问（HTTP %d）" % e.code
        return "服务器返回 HTTP %d" % e.code
    if isinstance(e, urllib.error.URLError):
        return "连不上（%s）" % (e.reason,)
    if isinstance(e, (socket.timeout, TimeoutError)):
        return "超时"
    if isinstance(e, (ValueError, KeyError, TypeError, AttributeError, IndexError)):
        return "返回的数据看不懂，接口可能改版了（%s）" % e.__class__.__name__
    return "%s：%s" % (e.__class__.__name__, e)


def is_offline(e):
    if isinstance(e, urllib.error.HTTPError):
        return False
    return isinstance(e, (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError))


def pmap(fn, items, workers=6):
    """并行跑，结果按原顺序返回；出错的位置放异常对象，不让一个失败拖垮全部"""
    items = list(items)
    out = [None] * len(items)
    if not items:
        return out
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(workers, len(items))) as ex:
        futs = {ex.submit(fn, x): i for i, x in enumerate(items)}
        for f in concurrent.futures.as_completed(futs):
            try:
                out[futs[f]] = f.result()
            except Exception as e:          # noqa: BLE001  每个失败都要原样交回给调用方
                out[futs[f]] = e
    return out


def interleave(lists):
    """轮流从每个列表取一个，让不同素材库、不同关键词的结果都排得上"""
    out, i = [], 0
    while True:
        added = False
        for lst in lists:
            if i < len(lst):
                out.append(lst[i])
                added = True
        if not added:
            return out
        i += 1


def clean(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def cell(s):
    return clean(s).replace("|", "/")


def safe_name(s, limit=40):
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", clean(s))
    s = re.sub(r"\s+", "_", s).strip("._ ")
    return s[:limit] or "asset"


def slugify(s, limit=40):
    s = re.sub(r"[^\w一-鿿]+", "-", clean(s).lower()).strip("-")
    return s[:limit] or "candidates"


def human(n):
    try:
        n = int(n)
    except (TypeError, ValueError):
        return ""
    if n >= 10000:
        return ("%.1f 万" % (n / 10000.0)).replace(".0 万", " 万")
    return str(n)


def num_cn(n, unit):
    """数字和中文之间留空格：4100 次下载、51.2 万次下载"""
    h = human(n)
    return h + unit if h.endswith("万") else h + " " + unit


def mmss(sec):
    sec = int(round(sec))
    return "%d:%02d" % (sec // 60, sec % 60)


def res_k(s):
    m = re.match(r"^\s*(\d+)\s*[kK]", str(s or ""))
    return int(m.group(1)) if m else 0


def ext_of(url, default=""):
    ext = os.path.splitext(urllib.parse.urlparse(url).path)[1]
    return ext.lower() if re.match(r"^\.[A-Za-z0-9]{1,5}$", ext or "") else default


def sniff_ext(data):
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    if data[:4] == b"GIF8":
        return ".gif"
    return None


def safe_join(folder, rel):
    parts = [p for p in str(rel).replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts or ".." in parts or re.match(r"^[A-Za-z]:", parts[0]):
        return None
    return os.path.join(folder, *parts)


def have_ffmpeg():
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def qpath(path):
    path = str(path).replace("\\", "/")
    return '"%s"' % path if re.search(r"\s", path) else path


def show(path):
    try:
        return os.path.relpath(path)
    except ValueError:              # Windows 上跨盘符时 relpath 会报错
        return path


SELF = os.path.abspath(__file__)


# ---------------------------------------------------------------- 种类和授权

KIND_ALIASES = {
    "image": "image", "img": "image", "photo": "image", "图片": "image", "照片": "image",
    "sfx": "sfx", "sound": "sfx", "音效": "sfx",
    "music": "music", "音乐": "music", "配乐": "music",
    "audio": "audio", "声音": "audio",
    "hdri": "hdri", "hdr": "hdri", "环境光": "hdri", "天空": "hdri",
    "texture": "texture", "material": "texture", "贴图": "texture", "材质": "texture",
    "model": "model", "3d": "model", "模型": "model",
    "mocap": "mocap", "motion": "mocap", "动捕": "mocap", "动作": "mocap",
    "font": "font", "字体": "font",
    "video": "video", "视频": "video",
    "all": "all", "全部": "all",
}
KIND_CN = {"image": "图片", "sfx": "音效", "music": "音乐", "audio": "声音", "hdri": "HDRI 环境光",
           "texture": "贴图和材质", "model": "3D 模型", "mocap": "动捕", "font": "字体", "video": "视频素材"}
SOURCES_FOR = {
    "image": ["openverse"], "sfx": ["openverse"], "music": ["openverse"], "audio": ["openverse"],
    "hdri": ["polyhaven", "ambientcg"],
    "texture": ["polyhaven", "ambientcg"],
    "model": ["polyhaven", "sketchfab", "ambientcg"],
}
LINK_ONLY = ("mocap", "font", "video")

LICENSE_LEVELS = {"cc0": ("cc0", "pdm"), "free": ("cc0", "pdm", "by"), "any": None}
LEVEL_CN = {"cc0": "只要 CC0 和公有领域", "free": "CC0、公有领域、CC BY", "any": "不过滤，用前自己看条款"}
LICENSE_LABEL = {"cc0": "CC0", "pdm": "公有领域", "by": "CC BY", "by-sa": "CC BY-SA", "by-nd": "CC BY-ND",
                 "by-nc": "CC BY-NC", "by-nc-sa": "CC BY-NC-SA", "by-nc-nd": "CC BY-NC-ND",
                 "sampling+": "CC Sampling+", "nc-sampling+": "CC NC-Sampling+"}
CC0_URL = "https://creativecommons.org/publicdomain/zero/1.0/"


def norm_kind(k):
    kind = KIND_ALIASES.get(str(k or "").strip().lower())
    if not kind:
        die("不认识的种类：%s。可选：image sfx music audio hdri texture model mocap font video" % k)
    return kind


def license_label(slug, version=""):
    slug = (slug or "").lower()
    label = LICENSE_LABEL.get(slug, slug.upper() if slug else "看页面")
    if version and slug not in ("cc0", "pdm", ""):
        label += " " + str(version)
    return label


def license_note(slug):
    slug = (slug or "").lower()
    if slug in ("cc0", "pdm"):
        return "随便用，不用署名"
    parts = slug.replace("+", "").split("-")
    notes = []
    if parts[0] == "by" or "sampling" in parts:
        notes.append("要署名")
    if "nc" in parts:
        notes.append("不能商用")
    if "nd" in parts:
        notes.append("不能改")
    if "sa" in parts:
        notes.append("衍生作品要用同样授权")
    return "，".join(notes) or "看页面上的条款"


def cand(**kw):
    c = {"n": 0, "source": "", "kind": "", "id": "", "title": "", "page": "", "creator": "",
         "license": "", "license_version": "", "license_label": "", "license_url": "",
         "attribution": "", "info": "", "thumb_urls": [], "thumb": "", "preview": "", "fetch": {}}
    c.update(kw)
    c["title"] = clean(c["title"]) or c["id"]
    if not c["license_label"]:
        c["license_label"] = license_label(c["license"], c["license_version"])
    c["thumb_urls"] = [u for u in c["thumb_urls"] if u]
    return c


# ---------------------------------------------------------------- Poly Haven

PH_API = "https://api.polyhaven.com"
PH_TYPES = {"hdri": "hdris", "texture": "textures", "model": "models"}


def ph_thumbs(info, slug):
    url = info.get("thumbnail_url") or ""
    if not url:
        url = "https://cdn.polyhaven.com/asset_img/thumbs/%s.png?width=256&height=256" % slug
        if info.get("img_version"):
            url += "&v=" + str(info["img_version"])
    big = re.sub(r"\b(width|height)=\d+", r"\1=512", url)
    return [big, url] if big != url else [url]


def ph_cand(slug, info, kind):
    mr = info.get("max_resolution") or []
    res = "%dK" % round(mr[0] / 1024.0) if mr and isinstance(mr[0], (int, float)) and mr[0] >= 1024 else ""
    attrs = info.get("attributes") if isinstance(info.get("attributes"), dict) else {}
    dl = info.get("download_count")
    parts = [res, "带骨骼" if attrs.get("rigged") else "", num_cn(dl, "次下载") if dl else ""]
    authors = info.get("authors") if isinstance(info.get("authors"), dict) else {}
    return cand(source="Poly Haven", kind=kind, id=slug, title=info.get("name") or slug,
                page="https://polyhaven.com/a/" + slug, creator=", ".join(authors),
                license="cc0", license_url=CC0_URL, info=" · ".join(p for p in parts if p),
                thumb_urls=ph_thumbs(info, slug), fetch={"api": "polyhaven", "id": slug})


def ph_local_search(q, t, n):
    """/search 接口不在时的退路：拉这一类的全部清单，在本地按关键词打分"""
    allx = fetch_json(PH_API + "/assets?" + urllib.parse.urlencode({"type": t}))
    words = [w for w in re.split(r"[\s,]+", q.lower()) if w]
    scored = []
    for slug, info in allx.items():
        if not isinstance(info, dict):
            continue
        name = (info.get("name") or slug).lower() + " " + slug.lower()
        tags = " ".join(info.get("tags") or []).lower()
        cats = " ".join(info.get("categories") or []).lower() + " " + str(info.get("category") or "").lower()
        score = sum(3 * (w in name) + 2 * (w in tags) + (w in cats) for w in words)
        if score:
            scored.append((score, info.get("download_count") or 0, slug, info))
    scored.sort(key=lambda x: (-x[0], -x[1]))
    return [(s, i) for _, _, s, i in scored[:n]]


def ph_search(q, kind, n, a):
    t = PH_TYPES[kind]
    try:
        data = fetch_json(PH_API + "/search?" + urllib.parse.urlencode({"q": q[:100], "t": t, "limit": n}))
        if isinstance(data, dict) and "results" not in data and isinstance(data.get("data"), dict):
            data = data["data"]
        slugs = [r["slug"] for r in data.get("results", []) if isinstance(r, dict) and r.get("slug")][:n]
        infos = pmap(lambda s: fetch_json(PH_API + "/info/" + urllib.parse.quote(s)), slugs)
        pairs = [(s, i) for s, i in zip(slugs, infos) if isinstance(i, dict)]
    except urllib.error.HTTPError as e:
        if e.code not in (400, 404, 405, 410):
            raise
        pairs = ph_local_search(q, t, n)
    return [ph_cand(s, i, kind) for s, i in pairs]


# ---------------------------------------------------------------- ambientCG

ACG_API = "https://ambientcg.com/api/v3/assets"
ACG_TYPES = {"hdri": "hdri", "texture": "material", "model": "3d-model"}


def acg_cand(x, kind):
    th = x.get("thumbnails") if isinstance(x.get("thumbnails"), dict) else {}
    thumbs = [th.get(k) for k in ("512-JPG-242424", "512-PNG", "256-JPG-242424", "1024-JPG-242424")]
    thumbs += [v for v in th.values() if isinstance(v, str)][:1]
    downloads = [d for d in (x.get("downloads") or []) if isinstance(d, dict) and d.get("url")]
    ress = sorted({res_k(d.get("attributes")) for d in downloads} - {0})
    info = ""
    if ress:
        info = "%dK" % ress[0] if len(ress) == 1 else "%dK–%dK" % (ress[0], ress[-1])
    return cand(source="ambientCG", kind=kind, id=x["id"], title=x.get("title") or x["id"],
                page=x.get("url") or "https://ambientcg.com/a/" + x["id"], creator="ambientCG",
                license="cc0", license_url=CC0_URL, info=info, thumb_urls=thumbs,
                fetch={"api": "ambientcg", "id": x["id"], "downloads": downloads})


def acg_search(q, kind, n, a):
    base = {"type": ACG_TYPES[kind], "limit": n, "sort": "popular",
            "include": "title,url,tags,thumbnails,downloads"}

    def one(query):
        data = fetch_json(ACG_API + "?" + urllib.parse.urlencode(dict(base, q=query)))
        return [x for x in data.get("assets") or [] if isinstance(x, dict) and x.get("id")]

    assets = one(q)
    words = [w for w in re.split(r"[\s,]+", q) if w]
    if not assets and len(words) > 1:
        # ambientCG 的多个关键词是"同时满足"，一起搜不到就拆开逐个搜
        seen, merged = set(), []
        for w in sorted(words, key=len, reverse=True)[:3]:
            for x in one(w):
                if x["id"] not in seen:
                    seen.add(x["id"])
                    merged.append(x)
        assets = merged
    return [acg_cand(x, kind) for x in assets[:n]]


# ---------------------------------------------------------------- Openverse

OV_API = "https://api.openverse.org/v1/"


def ov_search(q, kind, n, a):
    media = "images" if kind == "image" else "audio"
    allowed = LICENSE_LEVELS[a.license]
    params = {"q": q[:200], "page_size": min(20, max(n * 2, 10))}     # 匿名访问每页最多 20 条
    if allowed:
        params["license"] = ",".join(allowed)
    category = {"sfx": "sound_effect", "music": "music"}.get(kind)
    if category:
        params["category"] = category
    if media == "images" and getattr(a, "orientation", None):
        params["aspect_ratio"] = a.orientation
    endpoint = OV_API + media + "/?"
    data = fetch_json(endpoint + urllib.parse.urlencode(params))
    # Openverse 里许多 Freesound 录音的 category 为空，按音效筛选会漏掉。
    retry_by_source = kind == "sfx" and not data.get("results")
    if retry_by_source:
        params.pop("category")
        params["source"] = "freesound"
        data = fetch_json(endpoint + urllib.parse.urlencode(params))
    out = []
    for r in data.get("results") or []:
        if not isinstance(r, dict) or not r.get("id") or r.get("mature"):
            continue
        slug = (r.get("license") or "").lower()
        if allowed and slug not in allowed:
            continue
        origin = r.get("source") or r.get("provider") or ""
        if retry_by_source and (origin != "freesound" or r.get("category") not in (None, "", category)):
            continue
        filetype = (r.get("filetype") or "").lower()
        if media == "images":
            w, h = r.get("width"), r.get("height")
            parts = ["%sx%s" % (w, h) if w and h else "", filetype, origin]
            thumbs = [r.get("thumbnail")]
        else:
            dur = r.get("duration")
            parts = [mmss(dur / 1000.0) if dur else "", filetype, origin]
            if retry_by_source and not r.get("category"):
                parts.append("按来源补搜，分类待核")
            thumbs = []                 # 声音用试听文件画波形
        out.append(cand(source="Openverse", kind=kind, id=r["id"], title=r.get("title") or r["id"],
                        page=r.get("foreign_landing_url") or r.get("detail_url") or "",
                        creator=r.get("creator") or "", license=slug,
                        license_version=r.get("license_version") or "",
                        license_url=r.get("license_url") or "", attribution=r.get("attribution") or "",
                        info=" · ".join(p for p in parts if p), thumb_urls=thumbs,
                        fetch={"api": "openverse", "media": media, "url": r.get("url") or "",
                               "filetype": filetype, "filesize": r.get("filesize") or 0}))
        if len(out) >= n:
            break
    return out


# ---------------------------------------------------------------- Sketchfab

SF_API = "https://api.sketchfab.com/v3/"


def sf_thumbs(th):
    images = [i for i in ((th or {}).get("images") or []) if isinstance(i, dict) and i.get("url")]
    if not images:
        return []
    big = [i for i in images if (i.get("width") or 0) >= 400]
    best = min(big, key=lambda i: i.get("width") or 0) if big else max(images, key=lambda i: i.get("width") or 0)
    return [best["url"]]


def sf_faces(m):
    if m.get("faceCount"):
        return m["faceCount"]
    archives = m.get("archives") if isinstance(m.get("archives"), dict) else {}
    for k in ("glb", "gltf", "source", "usdz"):
        v = archives.get(k)
        if isinstance(v, dict) and v.get("faceCount"):
            return v["faceCount"]
    return 0


def sf_search(q, kind, n, a):
    slugs = {"cc0": ["cc0"], "free": ["cc0", "by"], "any": [None]}[a.license]
    lists = []
    for slug in slugs:
        params = {"type": "models", "q": q, "downloadable": "true", "count": min(24, max(n, 6))}
        if slug:
            params["license"] = slug
        if getattr(a, "max_faces", None):
            params["max_face_count"] = a.max_faces
        if getattr(a, "animated", False):
            params["animated"] = "true"
        data = fetch_json(SF_API + "search?" + urllib.parse.urlencode(params))
        lists.append([(m, slug) for m in data.get("results") or [] if isinstance(m, dict) and m.get("uid")])
    out = []
    for m, slug in interleave(lists)[:n]:
        lic = m.get("license")
        label = ""
        if not slug:
            if isinstance(lic, dict):
                slug = (lic.get("slug") or "").lower()
                label = lic.get("label") or ""
            elif isinstance(lic, str):
                label = lic
        faces = sf_faces(m)
        parts = [num_cn(faces, "面") if faces else "",
                 num_cn(m.get("likeCount"), "赞") if m.get("likeCount") else "",
                 "带动画" if m.get("animationCount") else ""]
        user = m.get("user") if isinstance(m.get("user"), dict) else {}
        out.append(cand(source="Sketchfab", kind=kind, id=m["uid"], title=m.get("name") or m["uid"],
                        page=m.get("viewerUrl") or "https://sketchfab.com/3d-models/" + m["uid"],
                        creator=user.get("displayName") or user.get("username") or "",
                        license=slug or "", license_label=label if (label and not LICENSE_LABEL.get(slug or "")) else "",
                        license_url=CC0_URL if slug == "cc0" else "",
                        info=" · ".join(p for p in parts if p), thumb_urls=sf_thumbs(m.get("thumbnails")),
                        fetch={"api": "sketchfab", "uid": m["uid"]}))
    return out


SEARCHERS = {"polyhaven": ph_search, "ambientcg": acg_search, "openverse": ov_search, "sketchfab": sf_search}
SOURCE_NAMES = {"polyhaven": "Poly Haven", "ambientcg": "ambientCG", "openverse": "Openverse", "sketchfab": "Sketchfab"}


# ---------------------------------------------------------------- 搜索链接（要登录或没有接口的站）

LINKS = {
    "image": [("Openverse（CC 授权图片）", "https://openverse.org/search/image?q={q}&license=cc0,pdm,by"),
              ("Wikimedia Commons", "https://commons.wikimedia.org/w/index.php?search={q}&title=Special:MediaSearch&type=image"),
              ("Pexels（Pexels 授权，免费可商用）", "https://www.pexels.com/search/{q}/"),
              ("Unsplash（Unsplash 授权，免费可商用）", "https://unsplash.com/s/photos/{q}"),
              ("Pixabay（Pixabay 授权，免费可商用）", "https://pixabay.com/images/search/{q}/")],
    "sfx": [("Freesound（已筛 CC0，要登录才能下载）", "https://freesound.org/search/?q={q}&f=license%3A%22Creative+Commons+0%22"),
            ("Openverse 音效", "https://openverse.org/search/audio?q={q}&category=sound_effect&license=cc0,pdm,by"),
            ("Pixabay 音效（Pixabay 授权）", "https://pixabay.com/sound-effects/search/{q}/")],
    "music": [("Openverse 音乐", "https://openverse.org/search/audio?q={q}&category=music&license=cc0,pdm,by"),
              ("Pixabay 音乐（Pixabay 授权）", "https://pixabay.com/music/search/{q}/"),
              ("Free Music Archive（授权逐首看）", "https://freemusicarchive.org/search?quicksearch={q}")],
    "hdri": [("Poly Haven（CC0）", "https://polyhaven.com/hdris?s={q}"),
             ("ambientCG（CC0）", "https://ambientcg.com/list?type=hdri&q={q}")],
    "texture": [("Poly Haven（CC0）", "https://polyhaven.com/textures?s={q}"),
                ("ambientCG（CC0）", "https://ambientcg.com/list?type=material&q={q}")],
    "model": [("Poly Haven（CC0）", "https://polyhaven.com/models?s={q}"),
              ("Sketchfab（只看能下载的，授权逐个看）", "https://sketchfab.com/search?features=downloadable&q={q}&type=models"),
              ("ambientCG（CC0）", "https://ambientcg.com/list?type=3d-model&q={q}")],
    "mocap": [("Mixamo（免费，要 Adobe 账号；人形角色可在线自动绑骨）",
               "https://www.mixamo.com/#/?page=1&query={q}&type=Motion%2CMotionPack"),
              ("CMU 动捕库（免费，按动作描述找，BVH 版本网上有转好的）", "http://mocap.cs.cmu.edu/")],
    "font": [("Google Fonts（开源字体，可商用）", "https://fonts.google.com/?query={q}"),
             ("Google Fonts 中文字体", "https://fonts.google.com/?lang=zh_Hans&query={q}")],
    "video": [("Pexels 视频（Pexels 授权）", "https://www.pexels.com/search/videos/{q}/"),
              ("Pixabay 视频（Pixabay 授权）", "https://pixabay.com/videos/search/{q}/"),
              ("Wikimedia Commons 视频", "https://commons.wikimedia.org/w/index.php?search={q}&title=Special:MediaSearch&type=video")],
}
LINKS["audio"] = LINKS["sfx"] + LINKS["music"]


def link_lines(queries, kind):
    kinds = [k for k in LINKS if k != "audio"] if kind == "all" else [kind]
    lines = []
    for k in kinds:
        lines.append("%s（%s）" % (KIND_CN.get(k, k), " / ".join(queries)))
        for name, tpl in LINKS[k]:
            for q in queries:
                lines.append("- %s：%s" % (name, tpl.replace("{q}", urllib.parse.quote(q, safe=""))))
        lines.append("")
    return lines


def cmd_links(a):
    kind = norm_kind(a.kind)
    queries = [clean(q) for q in a.queries if clean(q)]
    if not queries:
        die("要给至少一个关键词")
    print("\n".join(link_lines(queries, kind)).rstrip())


# ---------------------------------------------------------------- search

def grab_thumb(c, outdir):
    for url in c["thumb_urls"]:
        try:
            data = fetch(url)
        except Exception:          # noqa: BLE001  大图失败就退回原图链接
            continue
        ext = sniff_ext(data)
        if not ext:
            continue
        rel = "thumbs/%02d%s" % (c["n"], ext)
        path = os.path.join(outdir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        c["thumb"] = rel
        return


def grab_preview(c, outdir):
    """声音候选：下载试听文件，再画一张波形图当缩略图"""
    f = c["fetch"]
    url = f.get("url")
    if not url:
        return
    if f.get("filesize") and f["filesize"] > PREVIEW_CAP:
        c["preview_note"] = "文件太大，没下载试听"
        return
    ext = "." + f["filetype"] if f.get("filetype") else ext_of(url, ".mp3")
    rel = "previews/%02d_%s%s" % (c["n"], safe_name(c["title"], 30), ext)
    path = os.path.join(outdir, rel)
    download(url, path)
    c["preview"] = rel
    if have_ffmpeg():
        wrel = "thumbs/%02d.png" % c["n"]
        wpath = os.path.join(outdir, wrel)
        os.makedirs(os.path.dirname(wpath), exist_ok=True)
        p = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-y", "-i", path,
                            "-filter_complex", "showwavespic=s=640x240:colors=0xd8b26e",
                            "-frames:v", "1", wpath],
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if p.returncode == 0 and os.path.isfile(wpath):
            c["thumb"] = wrel


def sheet_label(c):
    t = c["title"].replace(",", " ").replace("，", " ")
    # 让 Day Environment HDRI 076 这类同名前缀的素材保留末尾编号。
    limit = 28 if t.isascii() else 16
    if len(t) > limit:
        t = t[:limit - 1] + "…"
    return "%d %s" % (c["n"], t)


def make_sheet(outdir, cands):
    items = [c for c in cands if c.get("thumb") and os.path.isfile(os.path.join(outdir, c["thumb"]))]
    mq = os.path.join(HERE, "media_qa.py")
    if len(items) < 2:
        return None, "带缩略图的候选不到两个，没拼对比图"
    if not have_ffmpeg():
        return None, "没装 ffmpeg，没拼对比图（缩略图在 thumbs/ 里）"
    if not os.path.isfile(mq):
        return None, "找不到同目录的 media_qa.py，没拼对比图（缩略图在 thumbs/ 里）"
    k = len(items)
    cols = 2 if k in (2, 4) else (3 if k in (3, 5, 6, 9) else 4)
    out = os.path.join(outdir, "候选对比图.jpg")
    cmd = ([sys.executable, mq, "grid"] + [os.path.join(outdir, c["thumb"]) for c in items] +
           ["--names", ",".join(sheet_label(c) for c in items), "--cols", str(cols), "--width", "480", "-o", out])
    p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0 or not os.path.isfile(out):
        tail = "\n".join(p.stderr.decode("utf-8", "replace").strip().splitlines()[-3:])
        return None, "拼对比图失败：" + tail
    return out, ""


def write_md(path, queries, kind, level, cands, sheet, failures, extra_links):
    audio = kind in ("sfx", "music", "audio")
    L = ["# 素材候选：%s" % " / ".join(queries), "",
         "种类：%s　授权：%s　时间：%s" % (KIND_CN.get(kind, kind), LEVEL_CN[level], time.strftime("%Y-%m-%d %H:%M")), ""]
    if sheet:
        L += ["![候选对比图](%s)" % os.path.basename(sheet), ""]
    elif any(c.get("thumb") for c in cands):
        # 缺少拼图工具或只有一张缩略图时，普通 Markdown 阅读器也能看图挑选。
        for c in cands:
            if c.get("thumb"):
                L += ["**%d**  ![%d](%s)" % (c["n"], c["n"], urllib.parse.quote(c["thumb"])), ""]
    head = "| 编号 | 名称 | 来源 | 授权 | 作者 | 说明 | %s页面 |" % ("试听 | " if audio else "")
    L += [head, "|" + "---|" * (head.count("|") - 1)]
    for c in cands:
        listen = ""
        if audio:
            listen = ("[听](%s) | " % urllib.parse.quote(c["preview"])) if c.get("preview") else (c.get("preview_note", "—") + " | ")
        L.append("| %d | %s | %s | %s | %s | %s | %s[打开](%s) |" % (
            c["n"], cell(c["title"]), c["source"], cell(c["license_label"]), cell(c["creator"]) or "—",
            cell(c["info"]) or "—", listen, c["page"]))
    L += ["", "授权：CC0 和公有领域随便用；CC BY 要署名（作者和链接）；NC 不能商用；ND 不能改；SA 衍生作品要用同样授权。"
          "Pexels、Pixabay、Unsplash 有各自的免费授权，用之前看一眼条款。", ""]
    if failures:
        L += ["没搜成的：" + "；".join(failures), ""]
    if extra_links:
        L += ["还可以手动去看：", ""] + extra_links + [""]
    L += ["下载选中的：`python3 %s get %s 编号 --to work/素材 --use \"用在哪\"`"
          % (qpath(SELF), qpath(os.path.dirname(path) or "."))]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")


def cmd_search(a):
    kind = norm_kind(a.kind)
    queries = [clean(q) for q in a.queries if clean(q)]
    if not queries:
        die("要给至少一个关键词")
    if kind == "all":
        die("search 要指定一个种类；想看所有素材站的链接用 links")
    if kind in LINK_ONLY:
        print("%s没有开放的搜索接口（多数要登录），在浏览器里打开这些链接挑，挑中的下载后记进素材清单：" % KIND_CN[kind])
        print("\n".join(link_lines(queries, kind)).rstrip())
        return
    sources = SOURCES_FOR[kind]
    if a.source:
        want = [s.strip().lower().replace(" ", "") for s in a.source.split(",")]
        sources = [s for s in sources if s in want]
        if not sources:
            die("这类素材能搜的库是：%s" % ", ".join(SOURCES_FOR[kind]))
    n = max(1, min(a.n, 12))

    jobs = [(q, s) for q in queries for s in sources]
    results = pmap(lambda job: SEARCHERS[job[1]](job[0], kind, n, a), jobs, workers=4)
    lists, failures, errors = [], [], []
    for (q, s), r in zip(jobs, results):
        if isinstance(r, Exception):
            errors.append(r)
            failures.append("%s（%s）%s" % (SOURCE_NAMES[s], q, why(r)))
        else:
            lists.append(r)
    picked, seen = [], set()
    for c in interleave(lists):
        if (c["source"], c["id"]) in seen:
            continue
        seen.add((c["source"], c["id"]))
        picked.append(c)
        if len(picked) >= n:
            break

    for msg in failures:
        note("没搜成：" + msg)
    if not picked:
        if errors and len(errors) == len(jobs) and all(is_offline(e) for e in errors):
            note("所有素材库都连不上：这个环境的命令行可能上不了外网。"
                 "改用网页搜索或浏览器工具，或者把下面的链接发给用户打开：")
            print("\n".join(link_lines(queries, kind)).rstrip())
            sys.exit(2)
        note("没搜到合适的。换个英文关键词、多给几个同义词、放宽授权（--license any），或者去网页上找：")
        print("\n".join(link_lines(queries, kind)).rstrip())
        sys.exit(1)

    outdir = a.output or os.path.join("素材候选", slugify(queries[0]))
    os.makedirs(outdir, exist_ok=True)
    for i, c in enumerate(picked, 1):
        c["n"] = i
    if kind in ("sfx", "music", "audio") and not a.no_previews:
        for c, r in zip(picked, pmap(lambda c: grab_preview(c, outdir), picked, workers=4)):
            if isinstance(r, Exception):
                c["preview_note"] = "试听没下成"
    pmap(lambda c: grab_thumb(c, outdir), [c for c in picked if not c.get("thumb")])
    sheet, sheet_msg = make_sheet(outdir, picked)

    api_names = {SOURCE_NAMES[s] for s in SOURCES_FOR[kind]}
    extra = [ln for ln in link_lines(queries[:1], kind)[1:] if ln and not any(nm in ln for nm in api_names)]
    for c in picked:
        c.pop("thumb_urls", None)
    with open(os.path.join(outdir, "candidates.json"), "w", encoding="utf-8") as f:
        json.dump({"version": VERSION, "queries": queries, "kind": kind, "license": a.license,
                   "created": time.strftime("%Y-%m-%d %H:%M:%S"), "candidates": picked}, f, ensure_ascii=False, indent=1)
    md = os.path.join(outdir, "候选.md")
    write_md(md, queries, kind, a.license, picked, sheet, failures, extra)

    print("搜到 %d 个候选（%s，授权：%s）→ %s" % (len(picked), KIND_CN[kind], LEVEL_CN[a.license], outdir))
    print()
    print("| 编号 | 名称 | 来源 | 授权 | 说明 |")
    print("|---|---|---|---|---|")
    for c in picked:
        extra_note = "" if c.get("thumb") else "（没有缩略图）"
        print("| %d | %s | %s | %s | %s%s |" % (c["n"], cell(c["title"]), c["source"], cell(c["license_label"]),
                                              cell(c["info"]) or "—", extra_note))
    print()
    print("对比图：%s" % sheet if sheet else sheet_msg)
    print("候选表：%s（含页面链接%s）" % (md, "和试听文件" if kind in ("sfx", "music", "audio") else ""))
    print("下载选中的：python3 %s get %s 编号 --to work/素材 --use \"用在哪\"" % (qpath(SELF), qpath(outdir)))


# ---------------------------------------------------------------- get

def pick_res(node, want):
    keys = [k for k in node if res_k(k) and isinstance(node[k], dict)]
    if not keys:
        return None
    w = res_k(want) or 2
    exact = [k for k in keys if res_k(k) == w]
    if exact:
        return exact[0]
    lower = [k for k in keys if res_k(k) < w]
    return max(lower, key=res_k) if lower else min(keys, key=res_k)


def first_leaf(d):
    for v in (d or {}).values():
        if isinstance(v, dict) and v.get("url"):
            return v
    return None


def extract_zip(path, folder):
    files = []
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            dest = safe_join(folder, info.filename)
            if not dest:
                note("跳过可疑的压缩包路径：" + info.filename)
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with z.open(info) as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out)
            files.append(dest)
    return files


def get_polyhaven(c, to, a):
    slug, kind = c["fetch"]["id"], c["kind"]
    files = fetch_json(PH_API + "/files/" + urllib.parse.quote(slug))
    want = a.res or "2k"
    fmt = (a.format or "").lower()
    saved = []
    if kind == "hdri":
        node = files.get("hdri") or {}
        res = pick_res(node, want)
        if not res:
            raise ValueError("没有 HDRI 文件")
        leaf = node[res].get(fmt or "hdr") or node[res].get("hdr") or node[res].get("exr") or first_leaf(node[res])
        path = os.path.join(to, "%s_%s%s" % (slug, res, ext_of(leaf["url"], ".hdr")))
        download(leaf["url"], path)
        return [path]
    if kind == "texture" and fmt not in ("gltf", "blend", "mtlx"):
        for mp in sorted(files):
            node = files[mp]
            if mp in ("blend", "gltf", "mtlx") or not isinstance(node, dict):
                continue
            res = pick_res(node, want)
            if not res:
                continue
            leaf = node[res].get(fmt or "jpg") or node[res].get("jpg") or node[res].get("png") or first_leaf(node[res])
            if not leaf:
                continue
            path = os.path.join(to, slug, "%s_%s_%s%s" % (slug, mp, res, ext_of(leaf["url"], ".jpg")))
            download(leaf["url"], path)
            saved.append(path)
        if not saved:
            raise ValueError("没有贴图文件")
        return saved
    fmt = fmt or "gltf"                                   # 模型，或者要整包的贴图
    node = files.get(fmt) or files.get("gltf") or files.get("blend") or files.get("fbx")
    if not isinstance(node, dict):
        raise ValueError("没有 %s 格式" % fmt)
    res = pick_res(node, want)
    if not res:
        raise ValueError("没有可下载的分辨率")
    leaf = node[res].get(fmt) or first_leaf(node[res])
    folder = os.path.join(to, slug)
    main = os.path.join(folder, os.path.basename(urllib.parse.urlparse(leaf["url"]).path) or slug)
    download(leaf["url"], main)
    saved.append(main)
    for rel, inc in (leaf.get("include") or {}).items():
        dest = safe_join(folder, rel)
        if dest and isinstance(inc, dict) and inc.get("url"):
            download(inc["url"], dest)
            saved.append(dest)
    return saved


def get_ambientcg(c, to, a):
    downloads = c["fetch"].get("downloads") or []
    if not downloads:
        raise ValueError("没有下载项")
    want = res_k(a.res or "2k") or 2
    if a.format:
        pref = [a.format.upper()]
    elif c["kind"] == "hdri":
        pref = ["HDR", "EXR", "JPG", "PNG"]
    else:
        pref = ["JPG", "PNG"]

    def score(d):
        attrs = str(d.get("attributes") or "").upper()
        r = res_k(attrs)
        f = attrs.split("-", 1)[1] if "-" in attrs else ""
        return (0 if r == want else (1 if r < want else 2), abs(r - want),
                pref.index(f) if f in pref else len(pref))

    d = min(downloads, key=score)
    attrs = safe_name(d.get("attributes") or "file", 20)
    ext = "." + str(d.get("extension") or ext_of(d["url"], ".zip") or "zip").lstrip(".")
    path = os.path.join(to, "%s_%s%s" % (c["fetch"]["id"], attrs, ext))
    download(d["url"], path)
    if ext.lower() == ".zip" and not a.keep_zip:
        files = extract_zip(path, os.path.join(to, c["fetch"]["id"]))
        os.remove(path)
        return files
    return [path]


def get_openverse(c, to, a):
    f = c["fetch"]
    if not f.get("url"):
        raise ValueError("没有文件链接")
    ext = "." + f["filetype"] if f.get("filetype") else ext_of(f["url"])
    path = os.path.join(to, "%s_%s%s" % (safe_name(c["title"]), safe_name(c["id"], 8), ext))
    download(f["url"], path)
    return [path]


def get_sketchfab(c, to, a):
    token = os.environ.get("SKETCHFAB_API_TOKEN", "").strip()
    if not token:
        raise Manual("Sketchfab 要登录才能下载。两种办法：1）在浏览器打开 %s ，登录后点 Download 选 glTF；"
                     "2）在 https://sketchfab.com/settings/password 复制 API token，"
                     "设成环境变量 SKETCHFAB_API_TOKEN 后再跑一次 get。" % c["page"])
    uid = c["fetch"]["uid"]
    data = fetch_json(SF_API + "models/%s/download" % urllib.parse.quote(uid),
                      headers={"Authorization": "Token " + token})
    order = ([a.format.lower()] if a.format else []) + ["glb", "gltf", "source", "usdz"]
    for key in order:
        v = data.get(key)
        if isinstance(v, dict) and v.get("url"):
            ext = {"glb": ".glb", "usdz": ".usdz"}.get(key, ".zip")
            base = "%s_%s" % (safe_name(c["title"]), safe_name(uid, 8))
            path = os.path.join(to, base + ext)
            download(v["url"], path)                    # 临时下载链接，不能带 token
            if ext == ".zip" and not a.keep_zip:
                files = extract_zip(path, os.path.join(to, base))
                os.remove(path)
                return files
            return [path]
    raise ValueError("下载接口没给文件链接")


GETTERS = {"polyhaven": get_polyhaven, "ambientcg": get_ambientcg, "openverse": get_openverse,
           "sketchfab": get_sketchfab}

LEDGER_HEAD = ("# 素材清单\n\n直接拿来用的现成素材都记在这里，发布和商用时有据可查。\n\n"
               "| 素材 | 用在哪 | 来源链接 | 授权 | 改了什么 |\n|---|---|---|---|---|\n")


def add_ledger(path, c, use):
    old = ""
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            old = f.read()
        if c.get("page") and c["page"] in old:
            return False
    slug = c.get("license") or ""
    lic = c.get("license_label") or license_label(slug)
    if slug not in ("cc0", "pdm"):
        who = ("：" + clean(c["creator"])) if c.get("creator") and "要署名" in license_note(slug) else ""
        lic += "（%s%s）" % (license_note(slug), who)
    row = "| %s | %s | %s | %s | — |\n" % (cell("%s（%s）" % (c["title"], c["source"])), cell(use or "待填"),
                                          cell(c.get("page")), cell(lic))
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        if not old:
            f.write(LEDGER_HEAD)
        elif not old.endswith("\n"):
            f.write("\n")
        f.write(row)
    return True


def add_credit(to, c):
    slug = c.get("license") or ""
    if slug in ("cc0", "pdm") or "要署名" not in license_note(slug):
        return None
    text = clean(c.get("attribution")) or "“%s” by %s, %s, %s" % (
        c["title"], c.get("creator") or "作者见页面", c.get("license_label"), c.get("page"))
    path = os.path.join(to, "署名.txt")
    old = ""
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            old = f.read()
    if text not in old:
        os.makedirs(to, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    return path


def cmd_get(a):
    jf = os.path.join(a.dir, "candidates.json")
    if not os.path.isfile(jf):
        die("找不到 %s，先用 search 搜一次" % jf)
    with open(jf, encoding="utf-8") as f:
        data = json.load(f)
    by_n = {c.get("n"): c for c in data.get("candidates", [])}
    to = a.to or os.path.join(a.dir, "选中")
    ledger = a.ledger or (os.path.join("brief", "素材清单.md") if os.path.isdir("brief")
                          else os.path.join(a.dir, "素材清单.md"))
    done = 0
    credits = set()
    for n in a.numbers:
        c = by_n.get(n)
        if not c:
            print("%d 号：没有这个编号（有 %s）" % (n, "、".join(str(k) for k in sorted(by_n))))
            continue
        try:
            files = GETTERS[c["fetch"]["api"]](c, to, a)
        except Manual as e:
            print("%d 号 %s：%s" % (n, c["title"], e))
            continue
        except Exception as e:      # noqa: BLE001  一个失败不影响下一个
            print("%d 号 %s 下载失败：%s。可以在浏览器打开 %s 手动下载" % (n, c["title"], why(e), c.get("page")))
            continue
        done += 1
        shown = ", ".join(show(p) for p in files[:4])
        more = "，共 %d 个文件" % len(files) if len(files) > 4 else ""
        added = add_ledger(ledger, c, a.use)
        credit = add_credit(to, c)
        if credit:
            credits.add(credit)
        print("%d 号 %s（%s）→ %s%s%s" % (n, c["title"], c.get("license_label"), shown, more,
                                         "" if added else "（素材清单里已经有了）"))
    if done:
        print("素材清单：%s" % ledger)
    for p in sorted(credits):
        print("要署名的素材，署名文字在：%s（发布时放进简介或片尾）" % p)
    if done < len(a.numbers):
        sys.exit(1)


# ---------------------------------------------------------------- main

def main():
    p = argparse.ArgumentParser(
        description="素材侦察：去开放素材库搜候选、出编号对比图、下载选中的并记进素材清单（需要能上外网）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="种类" + __doc__.split("种类", 1)[1])
    sub = p.add_subparsers(dest="cmd")

    s = sub.add_parser("search", help="搜候选：按授权过滤，出编号对比图和候选表")
    s.add_argument("queries", nargs="+", help="关键词，建议用英文；可以给几个同义词，分别搜再合并")
    s.add_argument("-k", "--kind", required=True,
                   help="image sfx music audio hdri texture model；mocap font video 只出链接")
    s.add_argument("--license", default="free", choices=["free", "cc0", "any"],
                   help="free（默认）CC0+公有领域+CC BY；cc0 只要 CC0；any 不过滤")
    s.add_argument("-n", type=int, default=6, help="最多几个候选（默认 6，最多 12）")
    s.add_argument("-o", "--output", help="候选放在哪个目录（默认 ./素材候选/<关键词>）")
    s.add_argument("--source", help="只搜这几个库，逗号隔开：polyhaven,ambientcg,openverse,sketchfab")
    s.add_argument("--orientation", choices=["wide", "tall", "square"], help="图片：横图、竖图、方图")
    s.add_argument("--max-faces", type=int, help="模型：最多多少面（只对 Sketchfab 有效）")
    s.add_argument("--animated", action="store_true", help="模型：只要带动画的（只对 Sketchfab 有效）")
    s.add_argument("--no-previews", action="store_true", help="声音：不下载试听文件")
    s.set_defaults(func=cmd_search)

    s = sub.add_parser("get", help="下载选中的编号，记进素材清单")
    s.add_argument("dir", help="search 输出的候选目录")
    s.add_argument("numbers", nargs="+", type=int, help="要下载的编号，可以给几个")
    s.add_argument("--to", help="下载到哪（默认 <候选目录>/选中）")
    s.add_argument("--res", help="分辨率，比如 1k 2k 4k（默认 2k，没有就取最接近的）")
    s.add_argument("--format", help="HDRI：hdr/exr；贴图：jpg/png，或 gltf/blend 整包；模型：gltf/blend/fbx/usd")
    s.add_argument("--use", help="用在哪，写进素材清单（比如“镜头 3 的天空”）")
    s.add_argument("--ledger", help="素材清单路径（默认 brief/素材清单.md；当前目录没有 brief 就放进候选目录）")
    s.add_argument("--keep-zip", action="store_true", help="压缩包下载后不解压")
    s.set_defaults(func=cmd_get)

    s = sub.add_parser("links", help="列出各素材站的搜索链接（不联网也能用）")
    s.add_argument("queries", nargs="+", help="关键词")
    s.add_argument("-k", "--kind", default="all", help="同 search 的种类，再加 all（默认）")
    s.set_defaults(func=cmd_links)

    a = p.parse_args()
    if not getattr(a, "func", None):
        p.print_help()
        sys.exit(1)
    try:
        a.func(a)
    except BrokenPipeError:          # 输出被 head 之类提前截断，安静退出
        try:
            sys.stdout = open(os.devnull, "w")
        except OSError:
            pass
        sys.exit(0)
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
