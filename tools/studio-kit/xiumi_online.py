"""Online adapter for Xiumi's own free catalogue and '另存给自己' action."""
import hashlib
import json
import uuid
from urllib.parse import urlencode

import httpx
from filelock import FileLock

from xiumi_account import SITE, session, signed_in

GOODS = SITE + "/api/show_goods/goodses"


def payload(status, data):
    if status in (401, 403):
        raise PermissionError("秀米要求登录或未授权。可运行 connect_xiumi 后扫码，再重试。")
    if not 200 <= status < 300 or not isinstance(data, dict) or data.get("code") != 0:
        raise ValueError(f"秀米请求未成功（HTTP {status}）；未取得模板。")
    return data["data"]


def free_item(row):
    return (row.get("price") == 0 and row.get("template_membership_flag") == 0
            and row.get("state_text") == "on_sale" and row.get("show_type_text") == "paper")


def summary(row):
    return {"goods_id":row["show_goods_id"], "title":row["show"]["title"],
            "author":row["seller"]["nickname"], "preview":row["show"]["show_url"], "price":0,
            "cover":str(row["show"].get("cover") or "").replace("//img.xiumi.us/", "https://img.xiumi.us/", 1)
            if str(row["show"].get("cover") or "").startswith("//") else row["show"].get("cover") or ""}


def catalog_url(query, page, latest=None):
    return GOODS + "?" + urlencode(dict(limit=72,page=page,show_type="paper",search=query,
                                        tag_id="",tag_name="",showgoods_type="paper",
                                        price_scope="free",by_nearest=int(latest) if latest is not None else int(not query),tpl_flag=0))


def catalog(query, page, limit, authenticated, latest=None):
    if not 0 <= page <= 999 or not 1 <= limit <= 72:
        raise ValueError("page must be 0..999 and limit 1..72")
    if query.lstrip("#").isascii() and query.lstrip("#").isdigit():
        res=httpx.get(f"{GOODS}/{int(query.lstrip('#'))}",timeout=20)
        rows=[]
        if res.status_code!=404:
            row=payload(res.status_code,res.json())
            if free_item(row): rows=[summary(row)]
        return {"results":rows,"page":0,"matches_on_page":len(rows),"next_page":None,"scope":"秀米商品编号"}
    if authenticated:
        with session() as ctx:
            res = ctx.request.get(catalog_url(query,page,latest),timeout=20000)
            data = payload(res.status, res.json())
    else:
        res = httpx.get(catalog_url("",page,latest),timeout=20)
        data = payload(res.status_code,res.json())
    rows = [r for r in data["goodses"] if free_item(r)]
    if query and not authenticated:
        rows = [r for r in rows if query.casefold() in " ".join([r["show"]["title"],
                r["show"].get("desc") or "",r["seller"]["nickname"]]).casefold()]
    return {"results":[summary(r) for r in rows[:limit]], "page":page, "matches_on_page":len(rows),
            "next_page": page+1 if (page+1)*72<data["count"] else None,
            "scope":"秀米全库关键词" if authenticated else "当页免费目录内筛选（每页最多72条）"}


def record(path, obj):
    temp = path.with_name(uuid.uuid4().hex + ".tmp")
    temp.write_text(json.dumps(obj,ensure_ascii=False),encoding="utf-8")
    temp.replace(path)


def owned_export(ctx, show_id):
    """Use the owner's editor's native copy output, keeping Xiumi's inline styles and SVG."""
    page = ctx.new_page()
    try:
        page.goto(f"{SITE}/studio/v5#/paper/for/{show_id}",wait_until="networkidle",timeout=45000)
        export = page.get_by_role("button",name="导出",exact=True)
        export.click(timeout=30000)
        page.get_by_text("先Ctrl+C",exact=False).first.wait_for(state="visible",timeout=15000)
        page.wait_for_function("getSelection().rangeCount && getSelection().toString().trim().length > 0",timeout=10000)
        return page.evaluate("""() => {const wrapper=document.createElement('div');
          wrapper.append(getSelection().getRangeAt(0).cloneContents());return wrapper.innerHTML}""")
    finally:
        page.close()


def acquire(root, goods_id, importer):
    if not isinstance(goods_id,int) or not 0 < goods_id < 2**53:
        raise ValueError("Use the numeric goods_id returned by search_xiumi_templates")
    receipts = root / "online"
    receipts.mkdir(exist_ok=True, parents=True)
    with session() as ctx:
        if not signed_in(ctx):
            raise PermissionError("尚未连接秀米。调用 connect_xiumi 后扫码一次。")
        # Namespace receipts by owner without storing account names or session credentials.
        response = ctx.request.get(SITE+"/api/user/info",timeout=15000)
        account = payload(response.status,response.json())["user"]
        owner = account.get("user_sid") or account.get("unique_uid")
        if not owner:
            raise RuntimeError("秀米未返回可验证的账号标识，未执行另存。")
        key = hashlib.sha256(str(owner).encode()).hexdigest()[:16]
        path = receipts / f"{key}-{goods_id}.json"
        with FileLock(str(path)+".lock",timeout=30):
            state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
            if state.get("template") and (root/"templates"/state["template"]/"template.html").is_file():
                return {**state,"reused":True}
            if state.get("state") == "submitting":
                raise RuntimeError(f"上次另存结果不明确，请核对秀米「我的图文」和回执 {path}")
            if not state.get("show_id"):
                res = ctx.request.get(f"{GOODS}/{goods_id}",timeout=15000)
                row = payload(res.status,res.json())
                if row["show_goods_id"] != goods_id or not free_item(row):
                    raise ValueError("只支持在售、非会员、价格为零的秀米图文模板")
                state = {**summary(row),"state":"submitting"}
                record(path,state)
                res = ctx.request.post(f"{SITE}/api/show_goods/purchased/goodses/{goods_id}/show",
                                       headers={"Origin":SITE,"Referer":SITE+"/"},timeout=30000,max_redirects=0)
                result = res.json()
                created = (res.status == 201 and result.get("message") == "Common:Created"
                           and isinstance(result.get("data"),dict) and result["data"].get("show_id"))
                if res.status in (400,401,403,404,422):
                    path.unlink()
                owned = result["data"] if created else payload(res.status,result)
                cloned_id = int(owned["show_id"])
                if cloned_id <= 0 or cloned_id == row["show_id"]:
                    raise RuntimeError("秀米未返回独立副本，请核对另存回执。")
                state.update(show_id=cloned_id,state="saved")
                record(path,state)
            markup = owned_export(ctx,state["show_id"])
            result = importer(markup,state["title"])
            state.update(template=result["template"],blocks=len(result["blocks"]),state="imported")
            record(path,state)
            return {**state,"reused":False}
