#!/usr/bin/env python3
"""MOGO user-web 视觉验证探针（CDP over WebSocket）。

用途：把改动后的 user-web 产物挂到本地静态服务，用 headless Edge 打开，
注入登录态令牌 + 主题，逐视图截图并回读关键 DOM（mg-status / mg-chip /
mg-empty-state / mg-msg-row 是否真实渲染，颜色是否来自令牌）。

用法：
    python3 scripts/dev/userweb_visual_probe.py <base_url> <out_dir> <session_json>
"""

import base64
import json
import os
import sys
import time
import urllib.request
from websocket import create_connection  # type: ignore


CDP_PORT = 9333

# 需要巡检的视图：探针 key → 左侧栏按钮文案
VIEWS = [
    ("plugins", "我的插件"),
    ("knowledge", "我的知识"),
    ("ontology", "我的本体"),
    ("orchestration", "编排画布"),
    ("todos", "审批待办"),
    ("portal", "资产门户"),
    ("scheduled", "定时任务"),
]


def http_json(url: str, method: str = "GET"):
    request = urllib.request.Request(url, method=method)
    with urllib.request.urlopen(request, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


class Session:
    def __init__(self, ws_url: str):
        self.ws = create_connection(ws_url, timeout=40)
        self.msg_id = 0

    def send(self, method: str, params=None):
        self.msg_id += 1
        mid = self.msg_id
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"{method} error: {msg['error']}")
                return msg.get("result", {})

    def eval(self, expr: str):
        result = self.send(
            "Runtime.evaluate",
            {"expression": expr, "returnByValue": True, "awaitPromise": True},
        )
        if result.get("exceptionDetails"):
            details = result["exceptionDetails"]
            raise RuntimeError(
                "eval error: %s | %s"
                % (details.get("text"), (details.get("exception") or {}).get("description"))
            )
        return result.get("result", {}).get("value")

    def screenshot(self, path: str, full: bool = False):
        params = {"format": "png"}
        if full:
            # 视口高度按内容撑开，否则长页面只截到首屏。
            self.send(
                "Emulation.setDeviceMetricsOverride",
                {"width": 1440, "height": 1400, "deviceScaleFactor": 1, "mobile": False},
            )
            time.sleep(0.4)
        data = self.send("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True})
        with open(path, "wb") as fh:
            fh.write(base64.b64decode(data["data"]))
        if full:
            self.send(
                "Emulation.clearDeviceMetricsOverride",
                {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False},
            )

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass


def new_tab(url: str) -> Session:
    target = http_json(f"http://127.0.0.1:{CDP_PORT}/json/new?about:blank", method="PUT")
    session = Session(target["webSocketDebuggerUrl"])
    session.send("Page.enable")
    session.send("Runtime.enable")
    session.send("Page.navigate", {"url": url})
    return session


INSPECT_JS = """
(() => {
  const q = (sel) => document.querySelectorAll(sel).length;
  const style = (sel) => {
    const el = document.querySelector(sel);
    if (!el) return null;
    const cs = getComputedStyle(el);
    return { color: cs.color, background: cs.backgroundColor, border: cs.borderColor };
  };
  const root = getComputedStyle(document.documentElement);
  return {
    title: document.title,
    statusCount: q('.mg-status'),
    chipCount: q('.mg-chip'),
    emptyCount: q('.mg-empty-state'),
    batchbarCount: q('.mg-batchbar'),
    gridCardCount: q('.mg-grid-card'),
    statCount: q('.mg-stat'),
    msgRowCount: q('.mg-msg-row'),
    composerShell: q('.mg-composer-shell'),
    welcomeCount: q('.mg-welcome'),
    statusSample: style('.mg-status'),
    chipSample: style('.mg-chip'),
    bodyBg: getComputedStyle(document.body).backgroundColor,
    bodyColor: getComputedStyle(document.body).color,
    tokenBrand: root.getPropertyValue('--mg-brand').trim(),
    tokenText1: root.getPropertyValue('--mg-text-1').trim(),
    loginDialogVisible: q('.n-modal'),
  };
})()
"""


def apply_theme(session: Session, theme: str):
    session.eval(
        "document.documentElement.classList.toggle('theme-dark', %s);"
        "localStorage.setItem('askai.theme-mode', %s);"
        % ("true" if theme == "dark" else "false", json.dumps(theme))
    )
    time.sleep(0.5)


def inject_auth(session: Session, sess: dict):
    """注入登录态（token / account / profile），让 SPA 跳过登录弹窗。"""
    payload = {
        "auth_token": sess["token"],
        "auth_account": sess["username"],
        "auth_user_profile": json.dumps(sess["profile"], ensure_ascii=False),
    }
    js = ";".join(
        "localStorage.setItem(%s, %s)" % (json.dumps(k), json.dumps(v))
        for k, v in payload.items()
    )
    session.eval(js)
    time.sleep(0.3)


def click_nav(session: Session, label: str):
    """点击左侧栏（或任意位置）上文案完全匹配的元素。"""
    return session.eval(
        """
        (() => {
          const target = %s;
          const nodes = [...document.querySelectorAll('button, a, [role="button"], li, div')];
          const hit = nodes.find(el => {
            if (el.children.length > 2) return false;
            const text = (el.textContent || '').trim();
            return text === target || text.startsWith(target);
          });
          if (!hit) return 'not-found';
          hit.click();
          return 'clicked';
        })()
        """ % json.dumps(label)
    )


def main():
    base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8899"
    out_dir = sys.argv[2] if len(sys.argv) > 2 else "/tmp/mogo-visual"
    sess_file = sys.argv[3] if len(sys.argv) > 3 else "/tmp/mogo-visual/session.json"
    os.makedirs(out_dir, exist_ok=True)
    os.chdir(out_dir)

    with open(sess_file) as fh:
        sess = json.load(fh)

    session = new_tab(base + "/index.html")
    time.sleep(2)
    inject_auth(session, sess)
    session.send("Page.reload", {"ignoreCache": True})
    time.sleep(5)

    results = []
    for theme in ("light", "dark"):
        apply_theme(session, theme)
        for key, label in VIEWS:
            clicked = click_nav(session, label)
            time.sleep(1.6)
            report = session.eval(INSPECT_JS) or {}
            shot = f"{key}-{theme}.png"
            session.screenshot(shot, full=True)
            results.append({
                "view": key,
                "label": label,
                "theme": theme,
                "clicked": clicked,
                "screenshot": shot,
                **report,
            })
        with open(f"report-{theme}.json", "w") as fh:
            json.dump(results, fh, ensure_ascii=False, indent=2)

    print(json.dumps(results, ensure_ascii=False, indent=2))
    session.close()


if __name__ == "__main__":
    main()
