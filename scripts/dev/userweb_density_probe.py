#!/usr/bin/env python3
"""MOGO user-web 密度切换专项验证（CDP over WebSocket）。

只跑「舒适档 vs 紧凑档」的横向对比，复用 userweb_visual_probe 的 Session 封装。
输出 JSON 报告 + 每个视图两档截图，便于人工比对。

用法：
    python3 scripts/dev/userweb_density_probe.py <base_url> <out_dir> <session_json>
"""

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from userweb_visual_probe import (  # noqa: E402
    apply_density,
    apply_theme,
    click_nav,
    inject_auth,
    new_tab,
)

# 覆盖六类已变量化的视图
VIEWS = [
    ("plugins", "我的插件"),
    ("scheduled", "定时任务"),
    ("ontology", "我的本体"),
    ("portal", "资产门户"),
    ("skills", "我的技能"),
    ("memory", "我的记忆"),
]

MEASURE_JS = """
(() => {
  const root = getComputedStyle(document.documentElement);
  const CARD_SEL = ['.metric-card', '.plugin-card', '.task-card', '.skill-card', '.tool-card',
                    '.memory-card', '.catalog-card', '.mg-grid-card'];
  const GRID_SEL = ['.metrics-row', '.plugin-grid', '.task-grid', '.skill-grid', '.tool-grid',
                    '.memory-grid', '.mg-stat-grid', '.catalog-grid'];
  const pick = (sels) => sels.map(s => document.querySelector(s)).find(Boolean) || null;
  const card = pick(CARD_SEL);
  const grid = pick(GRID_SEL);
  const cs = card ? getComputedStyle(card) : null;
  const rect = card ? card.getBoundingClientRect() : null;
  const gcs = grid ? getComputedStyle(grid) : null;
  const stat = document.querySelector('.mg-stat');
  const scs = stat ? getComputedStyle(stat) : null;
  const srect = stat ? stat.getBoundingClientRect() : null;
  const row = document.querySelector('.n-data-table-tr');
  const rcs = row ? getComputedStyle(row) : null;
  return {
    densityClass: document.documentElement.classList.contains('mg-density-compact'),
    stored: localStorage.getItem('askai.user-density'),
    cardMinHeight: root.getPropertyValue('--mg-density-card-min-height').trim(),
    cardPadding: root.getPropertyValue('--mg-density-card-padding').trim(),
    gridGap: root.getPropertyValue('--mg-density-grid-gap').trim(),
    rowHeight: root.getPropertyValue('--mg-density-row-height').trim(),
    cardSelector: card ? card.className.split(' ')[0] : null,
    cardActualHeight: rect ? Math.round(rect.height) : null,
    cardActualPadding: cs ? cs.padding : null,
    gridSelector: grid ? grid.className.split(' ')[0] : null,
    gridActualGap: gcs ? gcs.gap : null,
    gridActualCols: gcs ? gcs.gridTemplateColumns : null,
    statActualHeight: srect ? Math.round(srect.height) : null,
    statPadding: scs ? scs.padding : null,
    tableRowHeight: rcs ? rcs.height : null,
    cardCount: document.querySelectorAll(CARD_SEL.join(',')).length,
    statCount: document.querySelectorAll('.mg-stat').length,
  };
})()
"""


def main():
    base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8899"
    out_dir = sys.argv[2] if len(sys.argv) > 2 else "/tmp/mogo-density"
    sess_file = sys.argv[3] if len(sys.argv) > 3 else "/tmp/mogo-density/session.json"
    os.makedirs(out_dir, exist_ok=True)
    os.chdir(out_dir)

    with open(sess_file) as fh:
        sess = json.load(fh)

    session = new_tab(base + "/index.html")
    time.sleep(2)
    inject_auth(session, sess)
    session.send("Page.reload", {"ignoreCache": True})
    time.sleep(5)
    apply_theme(session, "light")

    rows = []
    for key, label in VIEWS:
        clicked = click_nav(session, label)
        time.sleep(1.6)
        for mode in ("comfortable", "compact"):
            apply_density(session, mode)
            # 截图会临时改视口并复位，测量前必须重新固定宽度，
            # 否则紧凑档落在窄视口上，网格退化成一列、测不出列宽变化。
            session.set_viewport(1600, 1000)
            time.sleep(0.6)
            row = session.eval(MEASURE_JS) or {}
            row["view"] = key
            row["label"] = label
            row["mode"] = mode
            row["clicked"] = clicked
            rows.append(row)
            session.screenshot(f"density-{key}-{mode}.png", full=True)

    with open("report-density.json", "w") as fh:
        json.dump(rows, fh, ensure_ascii=False, indent=2)

    print(json.dumps(rows, ensure_ascii=False, indent=2))
    session.close()


if __name__ == "__main__":
    main()
