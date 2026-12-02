#!/usr/bin/env bash
# ============================================================================
# fix_venv_shebang.sh
# ----------------------------------------------------------------------------
# 修正 venv 内脚本里**失效的绝对路径**（shebang / `VIRTUAL_ENV=` 等）。
#
# 为什么需要它：
#   venv 是不可重定位的——`bin/*` 每个脚本的 shebang、`bin/activate` 里的
#   `VIRTUAL_ENV=`、以及 `pyvenv.cfg` 相关引用全是**绝对路径**。仓库目录改名
#   （movo → mogo）或把 venv 复制到别处之后，这些路径全部指向不存在的目录，
#   表现为：
#
#       $ ./.venv/bin/pip --version
#       bad interpreter: /Users/.../movo/services/document-parser/.venv/bin/python3:
#       no such file or directory
#
#   而 `./.venv/bin/python -m pip` 仍然可用（python 本体是符号链接，能自解析），
#   所以很容易误判成「pip 坏了」。2026-12-02 实测 document-parser 的 venv 有
#   **23 个脚本**受影响（含 activate / celery / coverage / cffi-gen-src …）。
#
# 判断规则（只改**确认失效**的路径，不碰仍然有效的）：
#   1. shebang 指向的解释器不存在  → 改指本 venv 的 `bin/python`；
#   2. 文本里出现形如 `/…/.venv` 的路径且该 venv 根**不存在** → 替换为本 venv 根；
#   3. `--old <path>` 显式给出的旧路径 → 无条件替换（最可靠，推荐在改名后使用）。
#
# 用法：
#   scripts/fix_venv_shebang.sh                        # 自动探测 services/*/.venv 与 ./.venv
#   scripts/fix_venv_shebang.sh services/chat-api/.venv # 只处理指定 venv
#   scripts/fix_venv_shebang.sh --dry-run              # 只报告，不写文件
#   scripts/fix_venv_shebang.sh --old /old/path/.venv  # 显式旧根（可重复）
#   scripts/fix_venv_shebang.sh --check                # 只检查，有失效路径则 exit 1
#
# 幂等：已正确的 venv 再跑一次输出「0 个需修正」。
# 只改 `bin/` 下的**普通文本文件**；符号链接与二进制（python3、*.so）不动。
# ============================================================================

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

DRY_RUN=0
CHECK_ONLY=0
TARGETS=()
OLD_PATHS=()

usage() {
    sed -n '5,40p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --dry-run) DRY_RUN=1; shift ;;
        --check)   CHECK_ONLY=1; shift ;;
        --old)
            [[ $# -ge 2 ]] || { echo "错误：--old 需要一个路径参数" >&2; exit 2; }
            OLD_PATHS+=("$2"); shift 2 ;;
        -h|--help) usage; exit 0 ;;
        -*) echo "错误：未知参数 $1" >&2; exit 2 ;;
        *) TARGETS+=("$1"); shift ;;
    esac
done

# 默认探测：各服务 venv + 仓库根 venv（存在 bin/ 才算）
if [[ ${#TARGETS[@]} -eq 0 ]]; then
    shopt -s nullglob
    for candidate in "$REPO_ROOT"/services/*/.venv "$REPO_ROOT"/.venv; do
        [[ -d "$candidate/bin" ]] && TARGETS+=("$candidate")
    done
    shopt -u nullglob
fi

if [[ ${#TARGETS[@]} -eq 0 ]]; then
    echo "未找到任何 venv（services/*/.venv 或 ./.venv）；可显式传路径。" >&2
    exit 0
fi

PYTHON_BIN="${PYTHON:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
    echo "错误：需要 python3 来安全处理文件编码，但未找到 $PYTHON_BIN" >&2
    exit 2
fi

overall_rc=0
for venv in "${TARGETS[@]}"; do
    if [[ ! -d "$venv/bin" ]]; then
        echo "跳过 $venv（没有 bin/ 目录）"
        continue
    fi

    # 注意：`set -e` 下不能让 python 的非零退出直接终止脚本（--check 靠它表达
    # 「发现失效路径」），所以用 if/else 显式捕获返回码。
    if "$PYTHON_BIN" - "$venv" "$DRY_RUN" "$CHECK_ONLY" "${OLD_PATHS[@]+"${OLD_PATHS[@]}"}" <<'PY'
import os
import pathlib
import re
import sys

venv = pathlib.Path(sys.argv[1]).resolve()
dry_run = sys.argv[2] == "1"
check_only = sys.argv[3] == "1"
old_paths = sys.argv[4:]

# 必须 resolve：调用方可能传相对路径（services/chat-api/.venv），
# 未 resolve 会让拼出的 shebang 变成 `#!services/chat-api/.venv/bin/python`
# 这种非绝对路径（2026-12-02 实测踩过，53 个脚本被写坏后又修回）。
bin_dir = venv / "bin"
new_root = str(venv)

# 本 venv 的解释器：优先 python，其次 python3，再次按版本号挑一个
def _pick_interpreter() -> str:
    for name in ("python", "python3"):
        candidate = bin_dir / name
        if candidate.exists():
            return str(candidate)
    versioned = sorted(p for p in bin_dir.glob("python3.*") if not p.is_symlink())
    if versioned:
        return str(versioned[0])
    return str(bin_dir / "python3")

interpreter = _pick_interpreter()

# 形如 `/a/b/.venv` 或 `/a/b/.venv/sub`，捕获其中的 venv 根
VENV_ROOT_RE = re.compile(r"(/[^\s\"'=:;]*?/\.venv)(?=[/\s\"'=:;]|$)")

fixed: list[tuple[str, list[str]]] = []
scanned = 0

for path in sorted(bin_dir.iterdir()):
    if path.is_symlink() or not path.is_file():
        continue
    try:
        original = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue  # 二进制或不可读：不动
    scanned += 1
    text = original
    reasons: list[str] = []

    # 1) 显式指定的旧根：无条件替换（改名后最可靠）
    for old in old_paths:
        if old and old in text:
            text = text.replace(old, new_root)
            reasons.append(f"旧路径 {old}")

    # 2) shebang 解释器不存在（或不是绝对路径）→ 改指本 venv
    #    `#!services/...` 这类相对路径同样视为失效：内核按相对当前工作目录解析，
    #    换个目录执行就报错。
    lines = text.split("\n")
    if lines and lines[0].startswith("#!"):
        target = lines[0][2:].strip().split()
        interp = target[0] if target else ""
        if not interp.startswith("/") or not os.path.exists(interp):
            lines[0] = "#!" + interpreter
            text = "\n".join(lines)
            reasons.append("shebang")

    # 3) 自动探测：venv 根不存在才替换（仍有效的路径一律不碰）
    def _replace(match: re.Match[str]) -> str:
        root = match.group(1)
        if os.path.exists(root):
            return root
        if "自动探测" not in reasons:
            reasons.append("自动探测")
        return new_root

    text = VENV_ROOT_RE.sub(_replace, text)

    if text != original:
        fixed.append((path.name, reasons))
        if not dry_run and not check_only:
            path.write_text(text, encoding="utf-8")

label = "需修正" if (dry_run or check_only) else "已修正"
print(f"[{venv}] 扫描 {scanned} 个脚本，{label} {len(fixed)} 个")
for name, reasons in fixed:
    print(f"  - {name}（{' / '.join(reasons)}）")

if check_only and fixed:
    sys.exit(1)
PY
    then
        :
    else
        overall_rc=$?
    fi
done

if [[ $CHECK_ONLY -eq 1 && $overall_rc -ne 0 ]]; then
    echo "" >&2
    echo "检测到失效路径。运行 scripts/fix_venv_shebang.sh 修复（先 --dry-run 预览）。" >&2
elif [[ $DRY_RUN -eq 1 ]]; then
    echo ""
    echo "（--dry-run：未写入任何文件）"
fi

exit $overall_rc
