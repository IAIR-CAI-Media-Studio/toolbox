"""Local Xiumi component library and WeChat draft tools over MCP stdio."""
import asyncio
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import uuid
from copy import deepcopy
from html import escape
from pathlib import Path

from bs4 import BeautifulSoup, Comment, Tag
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field

from delivery import export_sections, review_desk, send_draft
from xiumi_online import acquire, catalog

from kit_config import WORKSPACE as ROOT
mcp = FastMCP("xiumi-wechat")
POLICY = "default-src 'none'; img-src data: https://statics.xiumi.us https://mmbiz.qpic.cn; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"


def directory(kind, ident):
    if not re.fullmatch(r"[0-9a-f]{32}", ident):
        raise ValueError("Invalid artifact ID")
    return ROOT / kind / ident


def load(kind, ident, filename):
    return (directory(kind, ident) / filename).read_text(encoding="utf-8")


def parse(html):
    return BeautifulSoup(html, "html.parser")


def fragment(html):
    if "<!--StartFragment-->" in html:
        html = html.split("<!--StartFragment-->", 1)[1].split("<!--EndFragment-->", 1)[0]
    doc = parse(html)
    root = doc.select_one("main#article") or doc.body or doc
    children = list(root.find_all(recursive=False))
    if len(children) == 1 and children[0].name in {"section", "article", "main", "div"}:
        root = children[0]
    for tag in root.find_all(["script", "style", "link", "iframe", "object", "embed", "form", "meta", "base", "button", "input"]):
        tag.decompose()
    for tag in [root, *root.find_all(True)]:
        for attr in list(tag.attrs):
            if attr.startswith("on") or attr in {"srcdoc", "srcset"}:
                del tag[attr]
        if tag.name == "a" and not str(tag.get("href", "")).startswith(("https://", "http://", "mailto:", "#")):
            tag.attrs.pop("href", None)
    return root


def text_slots(block):
    return [v for v in block.find_all(string=True) if not isinstance(v, Comment) and v.strip().strip("\u200b")]


def blocks(root):
    return [n for n in root.children if isinstance(n, Tag)]


def describe(root):
    return [{"index": i, "text": b.get_text(" ", strip=True)[:80], "texts": len(text_slots(b)),
             "images": len(b.select("img")), "svg": len(b.select("svg"))} for i, b in enumerate(blocks(root))]


def import_markup(html, name):
    root = fragment(html)
    if not blocks(root):
        raise ValueError("No article blocks found")
    # Store a neutral wrapper even when the clipboard returned several siblings.
    wrapper = parse("<section></section>").section
    if root.get("style"):
        wrapper["style"] = root["style"]
    for child in blocks(root):
        wrapper.append(deepcopy(child))
    data = str(wrapper)
    ident = hashlib.sha256(data.encode()).hexdigest()[:32]
    path = directory("templates", ident)
    path.mkdir(parents=True, exist_ok=True)
    for file, body in [("template.html", data), ("name.txt", name)]:
        tmp = path / uuid.uuid4().hex
        tmp.write_text(body, encoding="utf-8")
        tmp.replace(path / file)
    return {"template": ident, "name": name, "blocks": describe(wrapper)}


@mcp.tool()
def import_template(html_file: str, name: str = "") -> dict:
    """Import authorized Xiumi CF_HTML or article HTML once. Use an absolute file path."""
    path = Path(html_file).resolve(strict=True)
    return import_markup(path.read_text(encoding="utf-8-sig"), name or path.stem)


@mcp.tool()
async def search_xiumi_templates(query: str = "", page: int = 0, limit: int = 12, public_page: bool = False) -> dict:
    """Search Xiumi's LIVE free paper catalogue. Keyword searches use the connected account.
    public_page=True filters the public page locally; page is zero-based. Returns goods_id for fetch_xiumi_template."""
    return await asyncio.to_thread(catalog, query.strip(), page, limit, bool(query.strip()) and not public_page)


@mcp.tool()
async def fetch_xiumi_template(goods_id: int) -> dict:
    """Acquire a verified free Xiumi shop template in the connected account and import its components.
    Accepts a search result or a user-selected numeric shop ID; caches the owner's copy for retries."""
    return await asyncio.to_thread(acquire, ROOT, goods_id, import_markup)


@mcp.tool()
def connect_xiumi() -> dict:
    """Open interactive Xiumi sign-in once for this local connector when the account is disconnected."""
    subprocess.Popen([sys.executable, str(Path(__file__).with_name("xiumi_account.py"))],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)
    return {"next":"在独立浏览器窗口完成秀米登录。已有有效登录时窗口会自动关闭，然后可检索或获取模板。"}


@mcp.tool()
def import_clipboard(name: str) -> dict:
    """Import the current Windows rich HTML clipboard after the user copies a Xiumi template."""
    cmd = ("[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false);"
           "Add-Type -AssemblyName System.Windows.Forms;"
           "[Console]::Write([Windows.Forms.Clipboard]::GetText([Windows.Forms.TextDataFormat]::Html))")
    proc = subprocess.run(["powershell.exe", "-NoProfile", "-STA", "-Command", cmd],
                          capture_output=True, timeout=20, check=True)
    return import_markup(proc.stdout.decode("utf-8"), name)


@mcp.tool()
def list_templates() -> list[dict]:
    """List imported template IDs and names for future articles."""
    return [{"template": p.parent.name, "name": p.read_text(encoding="utf-8")}
            for p in sorted((ROOT / "templates").glob("*/name.txt"))]


@mcp.tool()
def inspect_template(template: str, index: int | None = None) -> dict:
    """List blocks or inspect all numbered text/image slots in one block."""
    root = parse(load("templates", template, "template.html")).section
    if index is None:
        return {"blocks": describe(root)}
    b = get_block(root, index)
    return {"texts": dict(enumerate(map(str, text_slots(b)))),
            "images": {i: str(n.get("src", ""))[:140] for i, n in enumerate(b.select("img"))}}


def get_block(root, index):
    children = blocks(root)
    if not 0 <= index < len(children):
        raise ValueError(f"Unknown block {index}")
    return children[index]


class Component(BaseModel):
    template: str
    index: int = Field(ge=0)
    texts: dict[int, str] = Field(default_factory=dict)
    images: dict[int, str] = Field(default_factory=dict)


def replace_assets(block, spec):
    slots = text_slots(block)
    for i, text in spec.texts.items():
        if not 0 <= i < len(slots):
            raise ValueError(f"Unknown text slot {i}")
        slot = slots[i]
        for j, line in enumerate(text.split("\n")):
            if j:
                slot.insert_before(parse("<br>").br)
            slot.insert_before(line)
        slot.extract()
    images = block.select("img")
    for i, filename in spec.images.items():
        if not 0 <= i < len(images):
            raise ValueError(f"Unknown image slot {i}")
        from PIL import Image
        path = Path(filename).resolve(strict=True)
        with Image.open(path) as im:
            mime = Image.MIME[im.format]
            if mime not in {"image/jpeg", "image/png", "image/gif", "image/webp"}:
                raise ValueError("Use JPEG, PNG, GIF or WebP")
            images[i]["data-ratio"] = str(im.height / im.width)
            images[i]["data-w"] = str(im.width)
        images[i]["src"] = "data:" + mime + ";base64," + base64.b64encode(path.read_bytes()).decode()


@mcp.tool()
def compose_article(title: str, components: list[Component], base_template: str | None = None) -> dict:
    """Compose ordered, repeatable blocks from one or more templates. Unspecified slots retain their source values."""
    if not components or not title.strip():
        raise ValueError("A title and at least one component are required")
    roots = {i: parse(load("templates", i, "template.html")).section
             for i in {c.template for c in components} | ({base_template} if base_template else set())}
    root = parse("<section></section>").section
    root["style"] = roots[base_template or components[0].template].get("style", "")
    for spec in components:
        child = deepcopy(get_block(roots[spec.template], spec.index))
        replace_assets(child, spec)
        root.append(child)
    doc = ('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" '
           'content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="'
           + POLICY + '"><title>' + escape(title) + '</title><style>body{margin:0 auto;max-width:650px;'
           'font-family:Arial,sans-serif}img{max-width:100%}</style><main id="article">' + str(root) + '</main></html>')
    ident = hashlib.sha256(doc.encode()).hexdigest()[:32]
    path = directory("articles", ident)
    path.mkdir(parents=True, exist_ok=True)
    temp = path / uuid.uuid4().hex
    temp.write_text(doc, encoding="utf-8")
    temp.replace(path / "article.html")
    recipe = {"title": title, "base_template": base_template, "components": [c.model_dump() for c in components]}
    # Different source recipes can produce the same article.
    payload = json.dumps(recipe, ensure_ascii=False, indent=2)
    recipe_file = path / ("recipe-" + hashlib.sha256(payload.encode()).hexdigest()[:16] + ".json")
    temp = path / uuid.uuid4().hex
    temp.write_text(payload, encoding="utf-8")
    temp.replace(recipe_file)
    return {"article": ident, "html": str(path / "article.html"), "recipe": str(recipe_file), "blocks": len(components)}


@mcp.tool()
def copy_article(article: str) -> dict:
    """Put editable article HTML and plain text onto the Windows clipboard, without opening a browser."""
    doc = parse(load("articles", article, "article.html"))
    content = doc.main.decode_contents()
    prefix = "<html><body><!--StartFragment-->"
    suffix = "<!--EndFragment--></body></html>"
    fmt = "Version:1.0\r\nStartHTML:{:010d}\r\nEndHTML:{:010d}\r\nStartFragment:{:010d}\r\nEndFragment:{:010d}\r\n"
    start = len(fmt.format(0, 0, 0, 0).encode())
    start_content = start + len(prefix)
    end_content = start_content + len(content.encode())
    cf_html = fmt.format(start, end_content + len(suffix), start_content, end_content) + prefix + content + suffix
    cmd = ("$ErrorActionPreference='Stop';[Console]::InputEncoding=[Text.UTF8Encoding]::new($false);"
           "Add-Type -AssemblyName System.Windows.Forms;$data=[Windows.Forms.DataObject]::new();"
           "$item=[Console]::In.ReadToEnd() | ConvertFrom-Json;"
           "$data.SetData('HTML Format',$item.html);$data.SetData('UnicodeText',$item.text);"
           "[Windows.Forms.Clipboard]::SetDataObject($data,$true,5,150)")
    subprocess.run(["powershell.exe", "-NoProfile", "-STA", "-Command", cmd], timeout=20, check=True,
                   input=json.dumps({"html":cf_html,"text":doc.main.get_text("\n",strip=True)}).encode(), capture_output=True)
    return {"copied": True, "article": article}


@mcp.tool()
async def render_article(article: str, width: int = 400) -> dict:
    """Render the article to ordered PNG sections and ZIP, verifying asset loading and mobile width."""
    return await asyncio.to_thread(export_sections, directory("articles", article) / "article.html", width)


@mcp.tool()
async def preview_article(article: str, width: int = 390) -> dict:
    """Build a portable mobile review desk with width selection and synchronized light/dark views."""
    return await asyncio.to_thread(review_desk, directory("articles", article) / "article.html", width)


@mcp.tool()
async def save_wechat_draft(article: str, cover_file: str, footer: str = "", width: int = 400, mode: str = "editable") -> dict:
    """Save a draft via Official Account API. editable keeps HTML text; images locks visual appearance. Requires WECHAT_APP_ID / WECHAT_APP_SECRET."""
    return await asyncio.to_thread(send_draft, directory("articles", article), cover_file, footer, width, mode)


@mcp.prompt()
def xiumi_to_wechat() -> str:
    """Use the local template library to produce and review a new Official Account article."""
    return ("用户指定网上模板时先 search_xiumi_templates，按候选 goods_id 调 fetch_xiumi_template；给出商品编号可直接获取。"
            "秀米要求登录时调用 connect_xiumi，请用户完成首次扫码。已有本地模板可 list_templates；自有文件也可 import_template。"
            "inspect_template 查看组件和槽位；只选择需要的组件，保留卡片、编号和时间轴，跳过没图的图片区。"
            "用 compose_article 一次传入标题、组件顺序、文字和本地图片。对照原材料核对日期、邮箱及模板占位词。"
            "成稿后调用 preview_article 生成多宽度明暗对照预览台，调用 render_article 取得独立长图。检查首尾、底色与文字对比、裁切、图文重叠和留白。"
            "发现问题修改组件或文案布局，重新 compose_article 和 render_article，复查后交付 HTML 和两张最终长图。深色图为 Chromium 模拟。"
            "只有用户要求保存公众号草稿时才 save_wechat_draft，以返回的 media_id 核对。")


import manuscripts as archive


def migration_source(job):
    v=archive.revision(ROOT,job["doc"],job["base"])
    src=parse(load("articles",v["article"],"article.html")).main
    urls=list(dict.fromkeys(re.findall(r"""https://[^\s"'()<>]+?\.(?:jpg|jpeg|webp)(?=[?"'()<>\s])""",str(src),re.I)))
    urls.extend(i["src"] for i in src.select("img[src]") if i["src"].split("?")[0] not in urls and i["src"] not in urls)
    return v,src,[str(x) for x in text_slots(src)],list(dict.fromkeys(urls))


@mcp.tool()
def inspect_migration(request_id:str)->dict:
    """Inventory source copy and pictures for transfer into target template blocks."""
    job=archive.task(ROOT,request_id)
    _,_,texts,images=migration_source(job)
    return {"texts":texts,"images":[x[:220] for x in images],"target":inspect_template(job["template"])}


@mcp.tool()
def fill_template_copy(template: str, doc: str, version: int, edits: list[dict], omit: list[str]) -> dict:
    """Clone the entire target. omit selects explicit surplus modules by CSS before editing. Each edit selects a unique element with selector and replaces its ordered nonblank texts via texts and/or an img via source_image (zero-based img index in the source version). All other DOM, CSS and graphics remain intact."""
    source = archive.revision(ROOT, doc, version)
    source_images = parse(load("articles", source["article"], "article.html")).main.select("img")
    root = parse(load("templates", template, "template.html")).section
    for selector in omit:
        matched = root.select(selector)
        if not matched:
            raise ValueError("No module matches " + selector)
        for node in matched:
            node.decompose()
    for edit in edits:
        matches = root.select(edit["selector"])
        if len(matches) != 1:
            raise ValueError("Expected one slot: " + edit["selector"])
        node = matches[0]
        if "texts" in edit:
            slots = text_slots(node)
            if len(slots) != len(edit["texts"]):
                raise ValueError("Text slot count differs: " + edit["selector"])
            for slot, value in zip(slots, edit["texts"]):
                slot.replace_with(value)
        if "source_image" in edit:
            index = edit["source_image"]
            if node.name != "img" or not 0 <= index < len(source_images):
                raise ValueError("Invalid source or target image")
            for attr in ("src", "alt", "data-w", "data-ratio"):
                node.attrs.pop(attr, None)
                if attr in source_images[index].attrs:
                    node[attr] = source_images[index][attr]
    old = parse(load("articles", source["article"], "article.html"))
    old.main.clear()
    old.main.append(root)
    html = str(old)
    ident = hashlib.sha256(html.encode()).hexdigest()[:32]
    folder = directory("articles", ident)
    folder.mkdir(parents=True, exist_ok=True)
    temp = folder / uuid.uuid4().hex
    temp.write_text(html, encoding="utf8")
    temp.replace(folder / "article.html")
    return {"article": ident, "html": str(folder / "article.html")}


@mcp.tool()
def migrate_template(request_id:str, layout:list[dict])->dict:
    """Build exclusively from requested target blocks. Each row: index, texts (ordered source index lists per target text slot), photo (optional source image index replacing target JPG photography including CSS). Empty slots drop sample text. Returns article for review."""
    job=archive.task(ROOT,request_id)
    v,src,texts,images=migration_source(job)
    template=parse(load("templates",job["template"],"template.html")).section
    wrapper=parse("<section></section>").section
    wrapper["data-jiantai-page"]="1"
    old=src.select_one("[data-jiantai-page]")
    wrapper["style"]=old.get("style","padding:0 18px") if old else "padding:0 18px"
    content=parse("<section></section>").section
    content["style"]=template.get("style","")
    wrapper.append(content)
    for row in layout:
        block=deepcopy(get_block(template,row["index"]))
        slots=text_slots(block)
        if len(row["texts"])>len(slots):raise ValueError("目标文字槽位不足")
        for n,slot in enumerate(slots):
            ids=row["texts"][n] if n<len(row["texts"]) else []
            if ids:slot.replace_with(" ".join(texts[i] for i in ids))
            elif slot.parent.name=="p" and len(text_slots(slot.parent))==1:slot.parent.decompose()
            else:slot.extract()
        if "photo" in row:
            url=images[row["photo"]]
            for tag in [block,*block.find_all(True)]:
                for attr in ("style","src","href","xlink:href"):
                    if attr in tag.attrs:
                        tag[attr]=re.sub(r"""https://[^\s"'()<>]+?\.(?:jpe?g|webp)(?:\?[^\s"'()<>]*)?""",lambda _:url,tag[attr],flags=re.I)
        content.append(block)
    if not layout:raise ValueError("请选择模板正文组件")
    lib=import_markup(str(wrapper),"迁移排版 · "+v["title"])
    return compose_article(v["title"],[Component(template=lib["template"],index=i) for i in range(len(lib["blocks"]))])


@mcp.tool()
def list_manuscripts() -> list[dict]:
    """List manuscript IDs and their active revisions."""
    return archive.document_list(ROOT)


@mcp.tool()
def read_manuscript(doc: str, version: int=0) -> dict:
    """Read a stage by JT identifier, or current head when version is 0."""
    v=archive.revision(ROOT,doc,version)
    path=directory("articles",v["article"])/"article.html"
    return {**v,"html_file":str(path),"text":parse(path.read_text(encoding="utf8")).main.get_text(" ",strip=True),
            "history":archive.history(ROOT,doc)}


@mcp.tool()
def read_edit_request(request_id: str) -> dict:
    """Read an operator's RQ request, exact base version and optional Xiumi template."""
    job=archive.task(ROOT,request_id)
    return {**job,"source":read_manuscript(job["doc"],job["base"])}


from mcp.server.fastmcp import Image as ProofImage


@mcp.tool()
def review_mobile_proof(article: str, width: int=390):
    """Inspect actual light/dark page pixels side by side, in reading order. Review spacing, headings, long translations, photos and duplicate sections before submission."""
    import io
    from PIL import Image as Bitmap
    report=export_sections(directory("articles",article)/"article.html",width)
    with Bitmap.open(report["light"]) as left, Bitmap.open(report["dark"]) as right:
        height=max(left.height,right.height)
        pieces=[]
        for top in range(0,height,1800):
            bottom=min(top+1800,height)
            pair=Bitmap.new("RGB",(width*2,(bottom-top+1)//2),"white")
            for i,img in enumerate((left,right)):
                crop=img.crop((0,top,img.width,bottom))
                pair.paste(crop.resize((width,pair.height),Bitmap.Resampling.LANCZOS),(width*i,0))
            buf=io.BytesIO()
            pair.save(buf,"JPEG",quality=85)
            pieces.append(ProofImage(data=buf.getvalue(),format="jpeg"))
        return pieces


@mcp.tool()
def finish_edit_request(request_id: str, article: str, stage: str) -> dict:
    """Commit a compose_article result to the requested parent revision. Safe on retry."""
    job=archive.task(ROOT,request_id)
    path=directory("articles",article)/"article.html"
    if job["result"]: return {"doc":job["doc"],"n":job["result"]}
    for width in (360,390,430):
        result=export_sections(path,width)
        failures=result["findings"]["light"]+result["findings"]["dark"]
        if failures:
            raise ValueError(f"{width}px 校样需修正：" + json.dumps(failures[:6],ensure_ascii=False))
    title=parse(path.read_text(encoding="utf8")).title.get_text(strip=True)
    return archive.commit(ROOT,job["doc"],job["base"],article,title,stage,request_id)


if __name__ == "__main__":
    mcp.run(transport="stdio")
