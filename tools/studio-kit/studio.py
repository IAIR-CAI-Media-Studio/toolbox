"""Local Xiumi editing workbench. Run python studio.py and open the printed URL."""
import io
import zipfile
import base64
import secrets
import kit_config as kit
import codex_review
import hashlib
import os
import re
import uuid
import json
import shutil
import subprocess
import sys
import tempfile
import threading
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response, FileResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

import server as core
import manuscripts as archive
from delivery import export_sections, review_desk

HERE = Path(__file__).resolve().parent
UI = HERE / "studio_ui"
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
kit.validate_web()
app.add_middleware(TrustedHostMiddleware, allowed_hosts=[urlsplit(kit.ORIGIN).hostname] if kit.ORIGIN else [kit.HOST,"localhost","127.0.0.1"])


@app.middleware("http")
async def local_actions(request: Request, call_next):
    if kit.PASSWORD:
        expected="Basic "+base64.b64encode(("studio:"+kit.PASSWORD).encode()).decode()
        if not secrets.compare_digest(request.headers.get("authorization","").encode(),expected.encode()):
            return JSONResponse({"detail":"请登录工作室"},401,headers={"WWW-Authenticate":'Basic realm="Studio Kit"'})
    if request.method != "GET" and request.headers.get("origin") != (kit.ORIGIN or str(request.base_url).rstrip("/")):
        return JSONResponse({"detail": "请从工作室页面进行操作。"}, 403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.exception_handler(Exception)
async def failure(request, exc):
    return JSONResponse({"detail": str(exc)[:400]}, 400)


@app.get("/")
def index():
    return RedirectResponse("/manuscripts")


@app.get("/manuscripts")
def manuscript_page():
    return FileResponse(UI / "hub.html")


@app.get("/preview")
def preview_page():
    return FileResponse(UI / "preview.html")


@app.get("/editor")
def editor_page():
    return FileResponse(UI / "index.html")


@app.get("/ui/{name}")
def ui(name: str):
    if name not in ("studio.css", "studio.js","history.js","shared.js","hub.js","preview.js"):
        raise HTTPException(404)
    return FileResponse(UI / name)


def clean(html):
    doc = core.parse(html)
    for tag in doc.select("script,style,iframe,object,embed,form,input,button,link,meta,base,foreignObject,video,audio,math"):
        tag.decompose()
    for tag in doc.find_all(True):
        for attr in list(tag.attrs):
            if attr.startswith("on") or attr in ("srcdoc","srcset","contenteditable","autofocus","action","target"):
                del tag[attr]
        for attr in ("src", "href", "xlink:href"):
            url = str(tag.get(attr,"")).strip()
            if not url:
                continue
            if tag.name == "img" and attr == "src" and url.startswith("data:image/"):
                continue
            if not url.startswith(("#","https://","mailto:")):
                del tag[attr]
    return str(doc)


def word_html(raw):
    import mammoth
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive_file:
            entries = archive_file.infolist()
            if len(entries)>4000 or sum(i.file_size for i in entries)>96_000_000:
                raise ValueError("Word 文档解压后过大，请拆分后导入")
            if "word/document.xml" not in archive_file.namelist():
                raise ValueError("请选择有效的 Word .docx 文档")
        result = mammoth.convert_to_html(io.BytesIO(raw), external_file_access=False,
                                         include_embedded_style_map=False)
    except (zipfile.BadZipFile, KeyError) as exc:
        raise ValueError("文件损坏或格式不符，请用 Word 另存为 .docx") from exc
    if len(result.value)>31_900_000:
        raise ValueError("内嵌图文超过工作台容量，请压缩图片或拆分文稿")
    html = clean(result.value)
    if not html.strip():
        raise ValueError("文档没有可导入的正文或内嵌图片")
    return {"html":html, "warnings":[m.message for m in result.messages]}


@app.post("/api/import-word")
async def import_word(request: Request):
    from starlette.concurrency import run_in_threadpool
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk)>24_000_000:
            raise HTTPException(413,"Word 文件超过 24 MB")
        raw.extend(chunk)
    return await run_in_threadpool(word_html, raw)


@app.get("/api/article-package/{ident}")
def article_package(ident: str):
    markup = core.load("articles",ident,"article.html")
    doc = core.parse(markup)
    types = {"jpeg":"jpg","png":"png","gif":"gif","webp":"webp","svg+xml":"svg","bmp":"bmp","tiff":"tiff"}
    out = io.BytesIO()
    seen = set()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr("article.html",markup)
        for idx, img in enumerate(doc.select("main img[src]"),1):
            src = img["src"]
            header, sep, payload = src.partition(",")
            ext = types.get(header.removeprefix("data:image/").removesuffix(";base64").lower())
            if sep and ext and header.endswith(";base64") and src not in seen:
                bundle.writestr(f"images/{idx:03d}.{ext}",base64.b64decode(payload))
                seen.add(src)
    return Response(out.getvalue(),media_type="application/zip")


@app.get("/api/start")
def start():
    path = kit.path(kit.settings.get("starter_article",""))
    if not path.is_file():
        return {"title":"未命名图文","html":"<section><p>在这里开始写作。</p></section>"}
    doc = core.parse(path.read_text(encoding="utf-8"))
    return {"title":doc.title.get_text(),"html":doc.main.decode_contents()}


@app.get("/api/library")
def library():
    ids={}
    for p in (core.ROOT/"online").glob("*.json"):
        receipt=json.loads(p.read_text(encoding="utf8"))
        if receipt.get("template"): ids[receipt["template"]]=receipt.get("goods_id")
    return [{**row,"goods_id":ids.get(row["template"])} for row in core.list_templates()]


@app.get("/api/templates/{ident}")
def template(ident: str):
    doc = core.parse(core.load("templates",ident,"template.html")).section
    return {"html":clean(str(doc)),"blocks":core.describe(doc)}


@app.get("/api/catalog")
def catalog(q: str="", page: int=0, order: str="auto"):
    return core.catalog(q.strip(), page, 72, bool(q.strip()), None if order=="auto" else order=="latest")


@app.post("/api/acquire/{goods}")
def acquire(goods: int):
    return core.acquire(core.ROOT, goods, core.import_markup)


@app.post("/api/connect")
def connect():
    return core.connect_xiumi()


class Article(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    html: str = Field(min_length=1, max_length=32_000_000)
    width: int = Field(default=390,ge=320,le=650)


@app.post("/api/save")
def save(article: Article):
    content = clean(article.html)
    markup = ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" '
              'content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" '
              'content="' + core.POLICY + '"><title>' + escape(article.title) + '</title>'
              '<style>body{margin:0 auto;max-width:650px;font:16px/1.65 Arial,sans-serif}img{max-width:100%}</style>'
              '</head><body><main id="article">' + content + '</main></body></html>')
    ident = hashlib.sha256(markup.encode()).hexdigest()[:32]
    folder = core.directory("articles",ident)
    folder.mkdir(parents=True,exist_ok=True)
    tmp = folder / uuid.uuid4().hex
    tmp.write_text(markup,encoding="utf-8")
    tmp.replace(folder/"article.html")
    return {"id":ident,"html":f"/files/{ident}/article.html"}


@app.post("/api/render/{ident}/{width}")
def render(ident: str, width: int):
    path = core.directory("articles",ident)/"article.html"
    export_sections(path,width)
    prefix = f"/files/{ident}/review-v4-{width}/"
    return {key:prefix+filename for key,filename in (("light","light.png"),("dark","dark.png"),("zip","sections.zip"))}


@app.post("/api/desk/{ident}/{width}")
def desk(ident: str, width: int):
    report = review_desk(core.directory("articles",ident)/"article.html", width)
    return {"url":f"/files/{ident}/"+Path(report["preview"]).name}


@app.get("/files/{ident}/{asset:path}")
def file(ident: str, asset: str):
    if not re.fullmatch(r"article\.html|review-desk-\d{3}\.html|review-v[34]-\d{3}/(?:light\.png|dark\.png|sections\.zip)",asset):
        raise HTTPException(404)
    path = core.directory("articles",ident) / asset
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path)


class Checkpoint(Article):
    doc: str=""
    parent: int=0
    stage: str=Field(default="编辑",max_length=120)
    force: bool=False


@app.post("/api/checkpoint")
def checkpoint(data: Checkpoint):
    article=save(data)
    return archive.commit(core.ROOT,data.doc,data.parent,article["id"],data.title,data.stage,force=data.force)


@app.get("/api/manuscripts")
def manuscripts(archived: bool=False):
    return archive.document_list(core.ROOT, archived)


@app.post("/api/manuscripts/{doc}/{action}")
def archive_document(doc: str, action: str):
    with archive.store(core.ROOT) as db:
        if not db.execute("SELECT 1 FROM docs WHERE id=?",(doc,)).fetchone():
            raise HTTPException(404,"找不到文稿")
        if action=="archive":
            db.execute("INSERT OR IGNORE INTO archived_docs VALUES(?)",(doc,))
        elif action=="recover":
            db.execute("DELETE FROM archived_docs WHERE doc=?",(doc,))
        else:
            raise HTTPException(404)
    return {"ok":True}


@app.get("/api/history/{doc}")
def history(doc: str):
    return archive.history(core.ROOT,doc)


@app.get("/api/version/{doc}/{n}")
def version(doc: str,n: int):
    v=archive.revision(core.ROOT,doc,n)
    v["html"]=core.parse(core.load("articles",v["article"],"article.html")).main.decode_contents()
    return v


@app.post("/api/restore/{doc}/{n}/{parent}")
def restore(doc: str,n: int,parent: int):
    v=archive.revision(core.ROOT,doc,n)
    return archive.commit(core.ROOT,doc,parent,v["article"],v["title"],f"恢复 v{n}",force=True)


@app.post("/api/version-action/{doc}/{n}/{action}")
def version_action(doc: str,n: int,action: str):
    with archive.store(core.ROOT) as db:
        row=db.execute("SELECT head FROM docs JOIN versions ON docs.id=versions.doc WHERE doc=? AND n=?",(doc,n)).fetchone()
        if not row: raise HTTPException(404)
        if action=="recover":
            db.execute("DELETE FROM trash WHERE doc=? AND n=?",(doc,n))
        elif action=="delete":
            if row[0]==n:
                other=db.execute("SELECT MAX(n) FROM versions v WHERE doc=? AND n!=? AND NOT EXISTS (SELECT 1 FROM trash t WHERE t.doc=v.doc AND t.n=v.n)",(doc,n)).fetchone()[0]
                if other is None: raise HTTPException(409,"请至少保留一个版本")
                db.execute("UPDATE docs SET head=? WHERE id=?",(other,doc))
            db.execute("INSERT OR IGNORE INTO trash VALUES(?,?)",(doc,n))
        else: raise HTTPException(404)
    return {"ok":True}


class EditRequest(BaseModel):
    doc: str
    base: int
    note: str=Field(min_length=1,max_length=6000)
    template: str=""
    goods_id: int | None=None


@app.post("/api/edit-request")
def edit_request(r: EditRequest):
    if r.template: core.load("templates",r.template,"name.txt")
    return archive.ask(core.ROOT,r.doc,r.base,r.note,r.template,r.goods_id)


@app.get("/api/run/{ident}")
def run_status(ident: str):
    job=archive.task(core.ROOT,ident)
    with archive.store(core.ROOT) as db:
        row=db.execute("SELECT state FROM runs WHERE id=?",(ident,)).fetchone()
    path=core.ROOT/"run-logs"/(ident+".log")
    output=""
    if path.is_file():
        with path.open("rb") as stream:
            stream.seek(max(0,path.stat().st_size-48000))
            output=stream.read(48000).decode("utf8","replace")
    output=re.sub(r"\x1b\[[0-9;]*[a-zA-Z]","",output)
    output=re.sub(r"[A-Za-z0-9+/=]{160,}","[长数据已折叠]",output)
    approval=codex_review.current(ident)
    return {"state":"等待审批" if approval else row[0] if row else "尚未启动","result":job["result"],"output":output,"approval":approval}


@app.get("/api/sessions")
def sessions():
    with archive.store(core.ROOT) as db:
        rows=db.execute("SELECT jobs.*,runs.state FROM jobs JOIN runs USING(id) WHERE runs.state='运行中' AND jobs.result IS NULL ORDER BY jobs.rowid DESC").fetchall()
    result=[]
    for row in rows:
        grant=codex_review.current(row["id"])
        result.append({**dict(row),"token":grant["token"] if grant else None})
    return result

class ApprovalDecision(BaseModel):
    session: bool=False
    token: str
    allow: bool
    values: dict[str,str]

@app.post("/api/approval/{ident}")
def approve(ident: str, decision: ApprovalDecision):
    codex_review.decide(ident,decision.token,decision.allow,decision.values,decision.session)
    return {"received":True}


@app.get("/api/terminals")
def terminals():
    return {a:kit.terminal_url(a) or ("desktop" if os.name=="nt" and not kit.REMOTE and kit.agent_binary(a) else None) for a in ("codex","claude","dsh")}

@app.post("/api/terminal/{agent}")
def open_agent_terminal(agent: str):
    if agent not in {"codex","claude","dsh"}: raise HTTPException(404)
    if kit.REMOTE or os.name!="nt" or not kit.agent_binary(agent):
        raise ValueError("此部署未启用桌面终端，请配置终端链接或使用文稿请求")
    core.ROOT.mkdir(parents=True,exist_ok=True)
    subprocess.Popen([os.environ.get("COMSPEC","cmd.exe"),"/d","/k",kit.agent_binary(agent),*(["web"] if agent=="dsh" else [])],cwd=core.ROOT,creationflags=subprocess.CREATE_NEW_CONSOLE)
    return {"opened":True}


@app.post("/api/dispatch/{ident}")
def dispatch(ident: str, agent: str="codex"):
    job=archive.task(core.ROOT,ident)
    if agent not in {"codex","claude","dsh"}: raise ValueError("未知 Agent")
    binary=kit.agent_binary(agent)
    if not binary: raise ValueError(f"工作室运行环境未找到 {agent} CLI")
    with archive.store(core.ROOT) as db:
        if job["result"]: return {"state":"已完成"}
        row=db.execute("SELECT state FROM runs WHERE id=?",(ident,)).fetchone()
        if row and row[0]=="运行中": return {"state":row[0]}
        db.execute("INSERT OR REPLACE INTO runs VALUES(?,?)",(ident,"运行中"))

    def worker():
        state="未提交版本，可重试或复制请求"
        try:
            with tempfile.TemporaryDirectory() as tmp:
                alias="mcp_servers.jiantai."
                args=[binary,"exec","--ephemeral","--skip-git-repo-check","-s","read-only",
                      "-c",alias+"command="+json.dumps(sys.executable),
                      "-c",alias+"args="+json.dumps([str(HERE/"server.py")]),
                      "-c",alias+"env.XIUMI_WORKSPACE="+json.dumps(str(core.ROOT)),
                      "-"]
                prompt=f"使用 jiantai 的 read_edit_request 读取 {ident}。按请求编辑文稿，可用 import_template 导入源 HTML、inspect_template、compose_article，再用 finish_edit_request 提交。有目标模板时先用 inspect_migration 提取起始稿文字与图片，按语义分配至新模板的标题、正文和图组，用 fill_template_copy 克隆完整模板并原位填槽；保留版头、根底图、装饰与嵌套卡片，明确列出删除的说明或多余模块；不得沿用旧正文只改色或替换开头。提交前调用 review_mobile_proof 看完整明暗分屏图，逐屏查正文对齐、翻译层级、拥挤标题、图文留白、重复与占位。修正后重新看最终版本。保留图文两侧页边距。自由选版时优先从多套免费模板选取不同用途的组件，先比较封面、组图、短文卡和收尾效果。以手机实际字号逐屏读完，核对每张图的顺序、比例和对应文字。只处理此请求。"
                if agent=="claude":
                    cfg={"mcpServers":{"jiantai":{"command":sys.executable,"args":[str(HERE/"server.py")],"env":{"XIUMI_WORKSPACE":str(core.ROOT)}}}}
                    config=Path(tmp)/"mcp.json"
                    config.write_text(json.dumps(cfg),encoding="utf8")
                    args=[binary,"-p","--verbose","--output-format","stream-json","--mcp-config",str(config),
                          "--allowedTools","mcp__jiantai__search_xiumi_templates,mcp__jiantai__fetch_xiumi_template,mcp__jiantai__list_templates,mcp__jiantai__read_edit_request,mcp__jiantai__inspect_template,mcp__jiantai__inspect_migration,mcp__jiantai__fill_template_copy,mcp__jiantai__migrate_template,mcp__jiantai__compose_article,mcp__jiantai__import_template,mcp__jiantai__review_mobile_proof,mcp__jiantai__finish_edit_request"]
                if agent=="dsh":
                    base=archive.revision(core.ROOT,job["doc"],job["base"])
                    source=core.load("articles",base["article"],"article.html")
                    Path(tmp,"source.html").write_text(source,encoding="utf8")
                    Path(tmp,"request.txt").write_text(job["note"],encoding="utf8")
                    if job["template"]: Path(tmp,"template.html").write_text(core.load("templates",job["template"],"template.html"),encoding="utf8")
                    dsh_cmd=[binary]
                    bin_dir=Path(binary).parent
                    modules=bin_dir.parent if bin_dir.name==".bin" else bin_dir/"node_modules"
                    shim=modules/"@deepseek-ai/dsh/lib/bin.js"
                    if Path(binary).suffix.lower()==".cmd" and shim.is_file() and shutil.which("node"):
                        dsh_cmd=[shutil.which("node"),str(shim)]
                    args=[*dsh_cmd,"--profile","headless","工作目录为 "+tmp+"。读取此目录的 request.txt 并修改 source.html，如存在 template.html，复制完整 template.html，原位替换文字与图片，保留底图、封面与嵌套卡片，把 source.html 的文字与配图逐项填入新组件；清除样本文字与照片，不沿用旧正文只改色。将完整成稿写入 result.html，保留 main#article 和 title。"]
                    prompt=""
                log=core.ROOT/"run-logs"/(ident+".log")
                log.parent.mkdir(exist_ok=True)
                with log.open("wb") as out:
                    out.write((agent+" · "+ident+"\n").encode());out.flush()
                    if agent=="codex":
                        code=codex_review.run(ident,binary,args[6:-1],tmp,prompt,out)
                    else:
                        code=subprocess.run(args,cwd=tmp,input=prompt.encode(),stdout=out,stderr=subprocess.STDOUT,
                                            timeout=1200,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)).returncode
                    out.write(f"\n[退出码 {code}]\n".encode())
                if agent=="dsh" and code==0 and Path(tmp,"result.html").is_file():
                    doc=core.parse(Path(tmp,"result.html").read_text(encoding="utf8"))
                    if doc.title and doc.select_one("main#article"):
                        saved=save(Article(title=doc.title.get_text(strip=True),html=doc.main.decode_contents()))
                        core.finish_edit_request(ident,saved["id"],"DSH 修改")
                if archive.task(core.ROOT,ident)["result"]: state="已完成"
                elif agent=="dsh" and code:
                    state=f"DSH 退出（{code}），请查看执行记录"
                    diagnostic=log.read_bytes()[-16000:]
                    if b"MISSING_CREDENTIAL" in diagnostic:
                        state="DSH 缺少模型凭据，请为后台运行环境配置 API Key"
                    elif b"dsh-sandbox-local" in diagnostic:
                        state="DSH 本地沙箱插件启动失败，请查看执行记录"
        except (RuntimeError,ValueError,OSError,subprocess.TimeoutExpired) as exc:
            with (core.ROOT/"run-logs"/(ident+".log")).open("ab") as out: out.write(str(exc).encode("utf8","replace"))
            state="启动失败或超时，可重试"
        finally:
            with archive.store(core.ROOT) as db:
                db.execute("UPDATE runs SET state=? WHERE id=?",(state,ident))
    threading.Thread(target=worker,daemon=True).start()
    return {"state":"运行中"}


if __name__ == "__main__":
    uvicorn.run(app,host=kit.HOST,port=kit.PORT)
