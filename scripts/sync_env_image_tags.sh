#!/usr/bin/env bash
# ============================================================================
# sync_env_image_tags.sh
# ----------------------------------------------------------------------------
# 把 `.env` 里 11 个 `MOGO_*_IMAGE`（对应 10 个应用镜像）的 tag 同步到指定版本。
#
# 为什么需要它：
#   `./mogo up` 会用 `git rev-parse --short HEAD` 派生 tag（**不读 .env**），
#   所以每次提交后构建出的镜像 tag 都会变；而 `.env` 只在「绕过 CLI 直接
#   `docker compose`」「drift / verify 比对」时才被读。两边不手动对齐就会脏成
#   「.env 指向一个本地不存在的 tag」（2026-11-20 实测：.env 是 d40a5f93，
#   运行栈是 999527c2，其中 user-web:d40a5f93 本地压根没有）。
#
# 用法：
#   scripts/sync_env_image_tags.sh                     # 同步到 git HEAD 短哈希
#   scripts/sync_env_image_tags.sh 999527c2            # 同步到指定 tag
#   scripts/sync_env_image_tags.sh --from-running      # 同步到运行中容器用的 tag
#   scripts/sync_env_image_tags.sh --check [tag]       # 只检查，不一致 exit 1
#
# 只改 `.env` 中形如 `<registry>/<svc>:<8位十六进制>` 的那 11 行，其它内容不动；
# `.env` 不入库，所以这是本机自维护动作，不产生提交。
# ============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${MOGO_ENV_FILE:-${ROOT_DIR}/.env}"

[[ -f "${ENV_FILE}" ]] || { echo "[error] 找不到 ${ENV_FILE}" >&2; exit 2; }

do_check=0
from_running=0
target=""
for arg in "$@"; do
  case "${arg}" in
    --check)        do_check=1 ;;
    --from-running) from_running=1 ;;
    -h|--help)      sed -n '2,28p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *)              target="${arg}" ;;
  esac
done

if [[ "${from_running}" -eq 1 ]]; then
  # 取运行中容器里出现最多的 `<registry>/<svc>:<tag>` 的 tag
  target="$(docker ps --format '{{.Image}}' 2>/dev/null \
    | grep -E '^[^/]+(:[0-9]+)?/' \
    | sed 's#.*:##' \
    | grep -E '^[0-9a-f]{8}$' \
    | sort | uniq -c | sort -rn | awk 'NR==1{print $2}')"
  [[ -n "${target}" ]] || { echo "[error] 无法从运行容器推断 tag（栈是否在跑？）" >&2; exit 2; }
fi

if [[ -z "${target}" ]]; then
  target="$(cd "${ROOT_DIR}" && git rev-parse --short HEAD 2>/dev/null || true)"
  [[ -n "${target}" ]] || { echo "[error] 无法确定 git HEAD，请显式传 tag" >&2; exit 2; }
fi

echo "==> 目标 tag: ${target}"

changed=0
tmp="$(mktemp)"
while IFS= read -r line; do
  if [[ "${line}" =~ ^(MOGO_[A-Z0-9_]+_IMAGE)=(.+):([0-9a-f]{8})$ ]]; then
    var="${BASH_REMATCH[1]}"; ref="${BASH_REMATCH[2]}"; cur="${BASH_REMATCH[3]}"
    if [[ "${cur}" != "${target}" ]]; then
      printf '%s=%s:%s\n' "${var}" "${ref}" "${target}" >> "${tmp}"
      echo "  ${var}: ${cur} → ${target}"
      changed=$((changed + 1))
      continue
    fi
  fi
  printf '%s\n' "${line}" >> "${tmp}"
done < "${ENV_FILE}"

if [[ "${do_check}" -eq 1 ]]; then
  rm -f "${tmp}"
  if [[ "${changed}" -gt 0 ]]; then
    echo "[FAIL] ${changed} 行与 ${target} 不一致（运行 scripts/sync_env_image_tags.sh ${target} 修正）" >&2
    exit 1
  fi
  echo "✅ .env 的镜像 tag 全部是 ${target}"
  exit 0
fi

if [[ "${changed}" -eq 0 ]]; then
  rm -f "${tmp}"
  echo "✅ 已是 ${target}，无需改动"
  exit 0
fi

cp "${ENV_FILE}" "${ENV_FILE}.bak-$(date +%Y%m%d-%H%M%S)"
mv "${tmp}" "${ENV_FILE}"
echo "✅ 已更新 ${changed} 行（备份：.env.bak-*）"
echo "   提示：若运行栈仍是旧 tag，用 MOGO_VERSION=${target} ./mogo up 让容器与 .env 对齐。"
