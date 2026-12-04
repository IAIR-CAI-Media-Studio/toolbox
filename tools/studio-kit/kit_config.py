"""Deployment settings shared by the web app, MCP server and browser worker."""
import os
import shutil
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

KIT = Path(__file__).resolve().parent
CONFIG = Path(os.environ.get("XIUMI_CONFIG", KIT / "studio.toml")).resolve()
settings = tomllib.loads(CONFIG.read_text(encoding="utf-8-sig")) if CONFIG.is_file() else {}

def setting(key, env, default=""):
    return os.environ.get(env,settings.get(key,default))

def path(value):
    return (CONFIG.parent / Path(value).expanduser()).resolve()

WORKSPACE = path(setting("workspace","XIUMI_WORKSPACE","data"))
PROFILE = path(setting("browser_profile","XIUMI_BROWSER_PROFILE",WORKSPACE / "browser-profile"))
CHANNEL = setting("browser_channel","XIUMI_BROWSER_CHANNEL") or None
HOST = setting("host","XIUMI_STUDIO_HOST","127.0.0.1")
PORT = int(setting("port","XIUMI_STUDIO_PORT",8876))
ORIGIN = setting("public_origin","XIUMI_STUDIO_ORIGIN").rstrip("/")
PASSWORD = setting("password","XIUMI_STUDIO_PASSWORD")
REMOTE = HOST not in ("127.0.0.1","localhost","::1") or bool(ORIGIN)
def validate_web():
    if REMOTE and not (ORIGIN and PASSWORD):
        raise ValueError("共享部署需要 public_origin 和 XIUMI_STUDIO_PASSWORD")
    if ORIGIN:
        u=urlsplit(ORIGIN)
        if u.scheme not in ("http","https") or not u.hostname or u.path or u.username or u.query or u.fragment:
            raise ValueError("public_origin 应为工作台的完整对外源地址")

def agent_binary(name):
    configured=settings.get("agents",{}).get(name)
    return shutil.which(str(path(configured))) if configured else (shutil.which(name+".exe") or shutil.which(name))

def terminal_url(name):
    url=settings.get("terminals",{}).get(name,"")
    return url if urlsplit(url).scheme in ("http","https") else ""
