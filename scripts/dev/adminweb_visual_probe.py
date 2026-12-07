#!/usr/bin/env python3
"""MOGO admin-web 视觉验证探针（CDP over WebSocket）。

打开管理端各业务页，统计 .mg-status / .mg-chip / .mg-empty-state /
.mg-batchbar 等界面范式类的真实渲染数量与颜色来源，并逐页截图。

用法：
    python3 scripts/dev/adminweb_visual_probe.py <base_url> <out_dir> <session_json>
"""

import base64
import json
import os
import sys
import time
import urllib.request
from websocket import create_connection  # type: ignore


CDP_PORT = 9334

# 需要巡检的视图：探针 key → (一级菜单, 二级菜单)
# 管理端侧栏是折叠分组菜单，二级项需先展开一级才出现。
VIEWS = [
    ("dashboard", ("工作台", "总览")),
    ("models", ("资源中心", "模型中心")),
    ("plugins", ("资源中心", "插件管理")),
    ("memories", ("资源中心", "记忆管理")),
    ("knowledge", ("资源中心", "知识文档")),
    ("ontologies", ("资源中心", "本体授权")),
    ("hooks", ("资源中心", "钩子规则")),
    ("skills", ("资产中心", "技能管理")),
    ("tools", ("资产中心", "工具与 MCP")),
    ("connectors", ("资产中心", "连接器市场")),
    ("employees", ("资产中心", "数字员工")),
    ("assets", ("资产中心", "资产评级")),
    ("templates", ("资产中心", "模板管理")),
    ("approvals", ("审批中心", None)),
    ("audit", ("系统审计", None)),
    ("ops", ("系统运维", None)),
    ("settings", ("设置", None)),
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
        if full:
            self.send(
                "Emulation.setDeviceMetricsOverride",
                {"width": 1600, "height": 1200, "deviceScaleFactor": 1, "mobile": False},
            )
            time.sleep(0.4)
        data = self.send("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True})
        with open(path, "wb") as fh:
            fh.write(base64.b64decode(data["data"]))
        if full:
            self.send(
                "Emulation.clearDeviceMetricsOverride",
                {"width": 1600, "height": 1000, "deviceScaleFactor": 1, "mobile": False},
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
  const tagCount = q('.n-tag');
  const statusCount = q('.mg-status');
  const tones = {};
  document.querySelectorAll('.mg-status').forEach((el) => {
    const cls = [...el.classList].find((c) => c.startsWith('mg-status--')) || 'none';
    tones[cls] = (tones[cls] || 0) + 1;
  });
  return {
    title: document.title,
    url: location.pathname,
    tagCount,
    statusCount,
    statusTones: tones,
    chipCount: q('.mg-chip'),
    emptyCount: q('.mg-empty-state'),
    batchbarCount: q('.mg-batchbar'),
    gridCardCount: q('.mg-grid-card'),
    statCount: q('.mg-stat'),
    metricCardCount: q('.metric-card'),
    statusSample: style('.mg-status'),
    bodyBg: getComputedStyle(document.body).backgroundColor,
    tokenBrand: root.getPropertyValue('--mg-brand').trim(),
    densityClass: document.documentElement.classList.contains('mg-density-compact'),
  };
})()
"""


def inject_auth(session: Session, sess: dict):
    """注入管理端登录态（askai-admin-auth），让 SPA 跳过登录页。"""
    payload = {
        "token": sess["token"],
        "profile": sess["profile"],
        "initialized": True,
    }
    session.eval(
        "localStorage.setItem(%s, %s)"
        % (json.dumps("askai-admin-auth"), json.dumps(json.dumps(payload, ensure_ascii=False)))
    )
    time.sleep(0.3)


def click_nav(session: Session, label: str):
    """点击侧栏中文案完全匹配的元素（取最深的叶子节点，避免命中分组标题）。"""
    return session.eval(
        """
        (() => {
          const target = %s;
          const nodes = [...document.querySelectorAll('a, li, span, div, button')];
          const hits = nodes.filter(el => {
            if (el.children.length > 2) return false;
            const text = (el.textContent || '').trim();
            return text === target || text.startsWith(target);
          });
          if (!hits.length) return 'not-found';
          // 取 DOM 深度最大的那个，避免命中包住子项的分组容器。
          const hit = hits[hits.length - 1];
          hit.click();
          return 'clicked';
        })()
        """ % json.dumps(label)
    )


def main():
    base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8900"
    out_dir = sys.argv[2] if len(sys.argv) > 2 else "/tmp/mogo-admin"
    sess_file = sys.argv[3] if len(sys.argv) > 3 else "/tmp/mogo-admin/session.json"
    os.makedirs(out_dir, exist_ok=True)
    os.chdir(out_dir)

    with open(sess_file) as fh:
        sess = json.load(fh)

    session = new_tab(base + "/admin/")
    time.sleep(2.5)
    inject_auth(session, sess)
    session.send("Page.reload", {"ignoreCache": True})
    time.sleep(6)

    results = []
    for key, (group, label) in VIEWS:
        click_nav(session, group)
        time.sleep(0.9)
        clicked = "clicked"
        if label:
            clicked = click_nav(session, label)
        time.sleep(2.0)
        report = session.eval(INSPECT_JS) or {}
        shot = f"{key}.png"
        session.screenshot(shot, full=True)
        results.append(
            {"view": key, "group": group, "label": label, "clicked": clicked, "screenshot": shot, **report}
        )

    with open("report.json", "w") as fh:
        json.dump(results, fh, ensure_ascii=False, indent=2)

    for row in results:
        print(
            "%-12s %-8s tag=%-3s status=%-3s tones=%-38s chip=%-2s empty=%-2s batch=%-2s grid=%-3s metric=%-3s %s"
            % (
                row["view"],
                row["clicked"],
                row["tagCount"],
                row["statusCount"],
                json.dumps(row["statusTones"], ensure_ascii=False),
                row["chipCount"],
                row["emptyCount"],
                row["batchbarCount"],
                row["gridCardCount"],
                row["metricCardCount"],
                row["url"],
            )
        )
    session.close()


if __name__ == "__main__":
    main()
