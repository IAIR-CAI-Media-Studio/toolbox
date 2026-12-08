"""Offline/mobile rendering and the Official Account draft-only adapter."""
from kit_config import CHANNEL
import base64
import hashlib
import io
import json
import logging
import os
import tempfile
import uuid
from html import escape
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile

import httpx
from bs4 import BeautifulSoup
from filelock import FileLock
from PIL import Image
from playwright.sync_api import sync_playwright

API = "https://api.weixin.qq.com/cgi-bin/"
# Request URLs contain access tokens.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


def export_sections(html, width):
    if not 320 <= width <= 650:
        raise ValueError("Use a logical width between 320 and 650 pixels")
    html = html.resolve(strict=True)
    folder = html.parent / f"review-v4-{width}"
    with FileLock(str(folder) + ".lock", timeout=120):
        if not (folder / "manifest.json").exists():
            with tempfile.TemporaryDirectory(dir=html.parent) as tmp:
                output = Path(tmp) / "output"
                output.mkdir()
                names = render(html, output, width, "light")
                render(html, output, width, "dark")
                with ZipFile(output / "sections.zip", "w") as bundle:
                    for name in names:
                        bundle.write(output / name, name)
                (output / "manifest.json").write_text(json.dumps(names), encoding="utf-8")
                output.rename(folder)
    names = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    return {"images": [str(folder / n) for n in names], "zip": str(folder / "sections.zip"),
            "light": str(folder / "light.png"), "dark": str(folder / "dark.png"),
            "findings": {mode:json.loads((folder/(mode+"-layout.json")).read_text(encoding="utf8")) for mode in ("light","dark")},
            "dark_model": "Chromium preferred dark scheme and automatic darkening; mobile simulation"}


def render(html, output, width, scheme):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=CHANNEL, headless=True)
        page = browser.new_page(viewport={"width": width, "height": 800}, device_scale_factor=2,
                                color_scheme=scheme, is_mobile=True, has_touch=True, service_workers="block")
        if scheme == "dark":
            page.context.new_cdp_session(page).send("Emulation.setAutoDarkModeOverride", {"enabled": True})
        failures = []

        def route(request):
            url = request.request.url
            parsed = urlsplit(url)
            if url == html.as_uri() or (parsed.scheme == "https" and parsed.hostname in
                                       {"statics.xiumi.us", "mmbiz.qpic.cn"}):
                request.continue_()
            else:
                request.abort()

        page.route("**/*", route)
        page.on("requestfailed", lambda req: failures.append(urlsplit(req.url).hostname or "local asset"))
        page.on("response", lambda res: failures.append(f"HTTP {res.status}") if res.status >= 400 else None)
        page.goto(html.as_uri(), wait_until="networkidle", timeout=45000)
        page.evaluate("async () => {await document.fonts.ready; await Promise.all([...document.images].map(i=>i.decode()))}")
        if failures:
            raise ValueError("Unloaded assets: " + ", ".join(set(failures)))
        if page.evaluate("document.documentElement.scrollWidth") > width:
            raise ValueError("Article overflows the selected mobile width")
        findings = page.locator("#article").evaluate("""root => {
          const issues = [];
          let narrowImageCards=0;
          for (const el of root.querySelectorAll('p,h1,h2,h3')) {
            const text=el.innerText.trim(), style=getComputedStyle(el), box=el.getBoundingClientRect();
            if (!text || !box.height) continue;
            const range=document.createRange();range.selectNodeContents(el);
            const lines=new Set([...range.getClientRects()].filter(r=>r.width>0).map(r=>Math.round(r.top))).size;
            const note=reason=>issues.push({reason,text:text.slice(0,64),lines,y:Math.round(box.top)});
            if(text.length>=20 && lines>=2 && parseFloat(style.fontSize)<14)note('连续正文在手机上小于 14px');
            if(text.length>=20 && lines>=2){
              let group=el.parentElement;
              while(group && group!==root && !group.querySelector('img'))group=group.parentElement;
              if(group && group!==root && group.querySelectorAll('img').length===1){
                const pic=group.querySelector('img').getBoundingClientRect();
                if(pic.width>35 && pic.width<root.clientWidth*.5 && pic.top<box.bottom && pic.bottom>box.top)narrowImageCards++;
              }
            }
            if(style.textAlign==='center' && lines>=4 && text.length>=45)note('长段落连续多行居中');
            if(lines>=4 && text.length>=65 && /^[A-Z0-9 ,.‘’!?—:;-]+$/.test(text) && parseFloat(style.fontSize)>=14)note('大段全大写英文接近正文字号');
            if(el.scrollWidth>el.clientWidth+2 && ['hidden','clip'].includes(style.overflowX))note('文字被容器横向裁切');
          }
          if(narrowImageCards>=6)issues.push({reason:'多段正文反复搭配侧边小图，请复核卡片节奏',count:narrowImageCards});
          return issues;
        }""")
        (output / (scheme+"-layout.json")).write_text(json.dumps(findings,ensure_ascii=False),encoding="utf8")
        # Include boundaries of paragraphs for oversized template containers.
        bounds = page.locator("#article").evaluate("""el => {
          const r=el.getBoundingClientRect();
          const cuts=[...el.querySelectorAll(':scope > section > *, p, h2, h3')].map(e=>Math.ceil(e.getBoundingClientRect().bottom));
          return [Math.floor(r.top), Math.ceil(r.bottom), cuts];
        }""")
        top, end, candidates = bounds
        if end <= top:
            raise ValueError("Empty article layout")
        # Capture one frame of the whole article, including parts below the viewport.
        capture = Image.open(io.BytesIO(page.screenshot(full_page=True, animations="disabled")))
        capture.save(output / f"{scheme}.png")
        if scheme == "dark":
            browser.close()
            return []
        scale = capture.width / width
        names = []
        while top < end:
            limit = min(end, top + 1600)
            bottom = end if limit == end else max((y for y in candidates if top + 400 <= y <= limit), default=limit)
            name = f"{len(names)+1:02}.png"
            capture.crop((0, round(top*scale), capture.width, round(bottom*scale))).save(output / name)
            names.append(name)
            top = bottom
        browser.close()
    return names


def review_desk(html, width=390):
    """Portable, offline viewer using real renders at each logical viewport width."""
    views = {}
    for size in sorted({360, width, 390, 430}):
        result = export_sections(html, size)
        views[size] = {theme: "data:image/png;base64," + base64.b64encode(
            Path(result[theme]).read_bytes()).decode("ascii") for theme in ("light", "dark")}
    doc = BeautifulSoup(html.read_text(encoding="utf-8"), "html.parser")
    payload = json.dumps({"title": doc.title.get_text() if doc.title else "文章预览",
                          "views": views, "defaultWidth": width}, ensure_ascii=False).replace("<", "\\u003c")
    shell = Path(__file__).with_name("review.html").read_text(encoding="utf-8")
    dest = html.parent / f"review-desk-{width}.html"
    tmp = dest.with_name(uuid.uuid4().hex + ".tmp")
    tmp.write_text(shell.replace("__REVIEW_DATA__", payload), encoding="utf-8")
    tmp.replace(dest)
    return {"preview": str(dest), "widths": sorted(views)}


def wechat(client, endpoint, **kwargs):
    try:
        response = client.post(API + endpoint, **kwargs)
        response.raise_for_status()
        result = response.json()
    except (httpx.HTTPError, ValueError):
        raise RuntimeError(f"WeChat {endpoint}: transport or response error") from None
    if result.get("errcode", 0):
        raise ValueError(f"WeChat {endpoint}: errcode {result['errcode']}")
    return result


def jpeg_asset(path, max_bytes):
    with Image.open(path) as original:
        img = original.convert("RGB")
    while True:
        for quality in (90, 80, 68):
            dest = io.BytesIO()
            img.save(dest, "JPEG", quality=quality, optimize=True)
            if dest.tell() <= max_bytes:
                return (path.stem + ".jpg", dest.getvalue(), "image/jpeg")
        if min(img.size) < 160:
            raise ValueError("Image exceeds upload limit")
        img.thumbnail((max(1, img.width*3//4), max(1, img.height*3//4)), Image.Resampling.LANCZOS)


def atomic_json(path, data):
    tmp = path.with_name(uuid.uuid4().hex + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def editable_body(folder, client, params):
    doc = BeautifulSoup((folder / "article.html").read_text(encoding="utf-8"), "html.parser")
    root = doc.main.section
    if root.find(["svg", "video", "audio"]) or any("url(" in t["style"].lower() for t in doc.select("[style]")):
        raise ValueError("SVG or CSS image detected. Use mode=images for this layout or simplify the template.")
    uploaded = {}
    for img in root.select("img"):
        src = img.get("src", "")
        if src not in uploaded:
            if src.startswith("data:image/") and ";base64," in src:
                raw = base64.b64decode(src.split(",", 1)[1], validate=True)
            elif urlsplit(src).scheme == "https" and urlsplit(src).hostname in {"statics.xiumi.us","mmbiz.qpic.cn"}:
                res = client.get(src)
                res.raise_for_status()
                raw = res.content
            else:
                raise ValueError("Replace this image slot with a local file before saving the draft")
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "article-image"
                path.write_bytes(raw)
                asset = jpeg_asset(path, 990_000)
            uploaded[src] = wechat(client, "media/uploadimg", params=params, files={"media":asset})["url"]
        img["src"] = uploaded[src]
    return str(root)


def send_draft(folder, cover_file, footer, width, mode="images"):
    if mode not in {"editable", "images"}:
        raise ValueError("Use editable or images")
    app_id = os.environ.get("WECHAT_APP_ID")
    secret = os.environ.get("WECHAT_APP_SECRET")
    if not app_id or not secret:
        raise ValueError("Set WECHAT_APP_ID and WECHAT_APP_SECRET in the MCP server environment")
    cover = Path(cover_file).resolve(strict=True)
    cover_data = jpeg_asset(cover, 2_000_000)
    title = BeautifulSoup((folder / "article.html").read_text(encoding="utf-8"), "html.parser").title.get_text()
    images = export_sections(folder / "article.html", width)["images"] if mode == "images" else []
    key = hashlib.sha256(json.dumps([app_id, mode, width, footer, hashlib.sha256(cover_data[1]).hexdigest()]).encode()).hexdigest()[:20]
    receipt = folder / f"draft-{key}.json"
    with FileLock(str(receipt) + ".lock", timeout=120):
        if receipt.exists():
            saved = json.loads(receipt.read_text(encoding="utf-8"))
            if "media_id" in saved:
                return saved
            raise ValueError(f"Previous draft/add result uncertain. Reconcile the draft box and receipt: {receipt}")
        with httpx.Client(timeout=30, follow_redirects=False) as client:
            token = wechat(client, "stable_token", json={"grant_type": "client_credential",
                           "appid": app_id, "secret": secret})["access_token"]
            params = {"access_token": token}
            body = [editable_body(folder, client, params)] if mode == "editable" else []
            for name in images:
                data = jpeg_asset(Path(name), 990_000)
                url = wechat(client, "media/uploadimg", params=params, files={"media":data})["url"]
                body.append('<p style="margin:0;line-height:0"><img style="display:block;width:100%" src="' +
                            escape(url, quote=True) + '"></p>')
            if footer:
                body.append("<p>" + escape(footer).replace("\n", "<br>") + "</p>")
            thumb = wechat(client, "material/add_material", params={**params, "type":"image"},
                           files={"media": cover_data})["media_id"]
            article = {"article_type":"news", "title":title, "content":"".join(body), "thumb_media_id":thumb}
            atomic_json(receipt, {"state":"submitting", "title":title})
            try:
                result = wechat(client, "draft/add", params=params, json={"articles":[article]})
            except ValueError:
                # WeChat explicitly rejected the draft, so a corrected retry is safe.
                receipt.unlink()
                raise
            saved = {"media_id":result["media_id"], "title":title, "receipt":str(receipt)}
            atomic_json(receipt, saved)
            return saved
