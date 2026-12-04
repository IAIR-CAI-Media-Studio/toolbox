"""Interactive first-time sign-in for the Xiumi connector's dedicated local profile."""
from kit_config import CHANNEL, PROFILE
import os
from contextlib import contextmanager
from pathlib import Path

from filelock import FileLock, Timeout
from playwright.sync_api import sync_playwright

SITE = "https://xiumi.us"


@contextmanager
def session(visible=False):
    profile = PROFILE
    profile.parent.mkdir(parents=True, exist_ok=True)
    try:
        with FileLock(str(profile) + ".lock", timeout=1), sync_playwright() as pw:
            ctx = pw.chromium.launch_persistent_context(
                str(profile), channel=CHANNEL,
                headless=not visible, viewport={"width":1280,"height":900})
            try:
                yield ctx
            finally:
                ctx.close()
    except Timeout:
        raise RuntimeError("秀米会话正在使用，请在登录窗口完成操作后重试。") from None


def signed_in(ctx):
    res = ctx.request.get(SITE + "/api/user/info", timeout=15000, fail_on_status_code=False)
    try:
        if res.status in (401,403):
            return False
        if not res.ok:
            raise RuntimeError(f"秀米账号状态检查失败：HTTP {res.status}")
        return res.json().get("code") == 0
    finally:
        res.dispose()


def login():
    import time
    with session(visible=True) as ctx:
        if signed_in(ctx):
            print("秀米连接已就绪。", flush=True)
            return
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(SITE + "/auth", wait_until="domcontentloaded")
        print("请在此独立 Edge 窗口登录秀米，完成后窗口自动关闭。", flush=True)
        for _ in range(150):
            time.sleep(2)
            if signed_in(ctx):
                print("秀米连接已就绪。", flush=True)
                return
        raise RuntimeError("登录等待已结束，可重新运行。")


if __name__ == "__main__":
    login()
