"""Relay Codex app-server requests to the operator reviewing this run."""
import json
import subprocess
import threading
import uuid

lock = threading.Lock()
pending = {}


def current(job):
    with lock:
        entry = pending.get(job)
        return entry["public"] if entry and not entry["event"].is_set() else None


def decide(job, token, allow, values, session=False):
    with lock:
        e = pending.get(job)
        if not e or e["public"]["token"] != token or e["event"].is_set():
            raise ValueError("该审批已结束或已更换")
        fields = e["public"]["fields"]
        if allow and (set(values) != set(fields) or any(values[k] not in opts for k,opts in fields.items())):
            raise ValueError("请选择有效的审批选项")
        if session and not (allow and e["public"]["session_available"]):
            raise ValueError("此操作只支持单次审批")
        e.update(allow=allow, values=values,session=session)
        e["event"].set()


def approval(job, method, params, proc):
    form = method == "mcpServer/elicitation/request"
    commands = {"item/commandExecution/requestApproval","item/fileChange/requestApproval"}
    if not form and method not in commands:
        raise ValueError("此请求类型尚未接入工作台")
    schema = params.get("requestedSchema") or {}
    fields={}
    if form:
        for key,prop in schema.get("properties",{}).items():
            choices=prop.get("enum") or [x.get("const") for x in prop.get("oneOf",[])]
            if not choices or not all(isinstance(x,str) for x in choices):
                return {"action":"decline","content":None}
            fields[key]=choices
    meta=params.get("_meta") or {}
    key=(job,params.get("threadId"),params.get("serverName"),meta.get("tool_name"))
    reusable=(form and not fields and all(isinstance(x,str) and x for x in key)
              and meta.get("codex_approval_kind")=="mcp_tool_call" and "session" in meta.get("persist",[]))
    if reusable and key in getattr(proc,"studio_grants",set()):
        return {"action":"accept","content":{}}
    public={"token":uuid.uuid4().hex,"method":method,"details":params,"fields":fields,"session_available":bool(reusable)}
    e={"public":public,"event":threading.Event(),"allow":False,"values":{}}
    with lock: pending[job]=e
    try:
        while not e["event"].wait(.5) and proc.poll() is None:
            pass
        if e.get("session"):
            if not hasattr(proc,"studio_grants"): proc.studio_grants=set()
            proc.studio_grants.add(key)
        if form: return {"action":"accept" if e["allow"] else "decline","content":e["values"] if e["allow"] else None}
        return {"decision":"accept" if e["allow"] else "decline"}
    finally:
        with lock: pending.pop(job,None)


def run(job,binary,config_args,cwd,prompt,out):
    import os
    proc=subprocess.Popen([binary,"app-server",*config_args],cwd=cwd,stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,stderr=out,encoding="utf8",errors="replace",
        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    def send(message):
        proc.stdin.write(json.dumps(message,ensure_ascii=True)+"\n")
        proc.stdin.flush()
    timer=threading.Timer(1200,proc.kill)
    timer.start()
    try:
        send({"id":1,"method":"initialize","params":{"clientInfo":{"name":"jiantai","version":"1.0"},"capabilities":{"experimentalApi":True}}})
        for line in proc.stdout:
            msg=json.loads(line); m=msg.get("method"); i=msg.get("id"); p=msg.get("params") or {}
            if m and i is not None:
                try: answer=approval(job,m,p,proc)
                except ValueError as exc:
                    send({"id":i,"error":{"code":-32601,"message":str(exc)}})
                else: send({"id":i,"result":answer})
            elif "error" in msg: raise RuntimeError(str(msg["error"]))
            elif i==1:
                send({"method":"initialized"})
                send({"id":2,"method":"thread/start","params":{"cwd":cwd,"sandbox":"read-only","approvalPolicy":"on-request","ephemeral":True}})
            elif i==2:
                send({"id":3,"method":"turn/start","params":{"threadId":msg["result"]["thread"]["id"],"input":[{"type":"text","text":prompt}]}})
            elif m=="turn/completed":
                turn=p["turn"]
                if turn["status"]!="completed": raise RuntimeError(str(turn.get("error") or turn["status"]))
                return 0
            elif m=="item/agentMessage/delta" or m=="item/started":
                text=p.get("delta") or "\n["+str(p.get("item",{}).get("tool") or p.get("item",{}).get("type"))+"]\n"
                out.write(text.encode());out.flush()
        raise RuntimeError("Codex 会话已关闭")
    finally:
        timer.cancel()
        proc.kill()
        proc.wait()
