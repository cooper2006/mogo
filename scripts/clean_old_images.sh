#!/usr/bin/env bash
# ============================================================================
# clean_old_images.sh
# ----------------------------------------------------------------------------
# 删除旧 tag 的应用镜像，只保留 `.env` 当前指向的那一套。
#
# 为什么需要它：
#   `./mogo build` 用 `git rev-parse --short HEAD` 派生 tag，所以每次提交后
#   再构建都会生成一整套新的 `127.0.0.1:8080/movo/<svc>:<8位哈希>` 镜像；旧
#   tag 的 10 个镜像不会自动消失（2026-11-24 实测：一次重建后本地同时留着
#   `92ba2214`、`2706833d`、`8885e93c` 三套，每套数 GB）。
#
# 判据（与 scripts/sync_env_image_tags.sh 用同一个正则）：
#   `MOGO_[A-Z0-9_]+_IMAGE=<repo>:<8位十六进制>`
#   只有这 11 行（10 个应用镜像）算「应用镜像」。mongo / redis / weaviate 与
#   监控组件的 tag 是 `6.0.20`、`v2.53.4` 这类语义版本，不匹配该正则，因此
#   永远不会被本脚本删除。
#
# 用法：
#   scripts/clean_old_images.sh                  # 保留 .env 的 tag，删其余
#   scripts/clean_old_images.sh --dry-run        # 只打印将删除什么
#   scripts/clean_old_images.sh --keep 2706833d  # 显式指定要保留的 tag
#
# 安全性：
#   * 先按 tag 过滤，`<none>`（悬空层）不归本脚本管，交给 docker image prune；
#   * 被任何容器（含已停止的）引用的镜像跳过不删，只报 warning；
#   * 单个 rmi 失败不致命（例如镜像被别的 tag 共享同一层），最后汇总退出码；
#   * .env 里 11 行 tag 不一致时按出现最多的那个保留并告警——那通常意味着
#     `.env` 没跑过 `make env-sync-tag`，先对齐再清理才安全。
# ============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${MOGO_ENV_FILE:-${ROOT_DIR}/.env}"
DOCKER_BIN="${DOCKER_BIN:-docker}"

die() { printf '[error] %s\n' "$1" >&2; exit 2; }

dry_run=0
keep=""
while [[ "$#" -gt 0 ]]; do
  case "$1" in
    --dry-run) dry_run=1; shift ;;
    --keep)
      [[ -n "${2:-}" ]] || die "--keep 需要一个 tag"
      keep="$2"; shift 2 ;;
    -h|--help) sed -n '2,36p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "未知参数: $1（用 --help 查看用法）" ;;
  esac
done

[[ -f "${ENV_FILE}" ]] || die "找不到 ${ENV_FILE}"
command -v "${DOCKER_BIN}" >/dev/null 2>&1 || die "找不到 docker"
"${DOCKER_BIN}" info >/dev/null 2>&1 || die "docker 未运行"

# --- 从 .env 收集应用镜像 (repo, tag)，并去重 repo -------------------------
declare -a repos=()
declare -a tags=()
while IFS= read -r line; do
  if [[ "${line}" =~ ^(MOGO_[A-Z0-9_]+_IMAGE)=(.+):([0-9a-f]{8})$ ]]; then
    repos+=("${BASH_REMATCH[2]}")
    tags+=("${BASH_REMATCH[3]}")
  fi
done < "${ENV_FILE}"

[[ "${#repos[@]}" -gt 0 ]] \
  || die "${ENV_FILE} 里没有找到 <registry>/<svc>:<8位哈希> 形式的 MOGO_*_IMAGE"

declare -a unique_repos=()
for r in "${repos[@]}"; do
  seen=0
  for u in ${unique_repos[@]+"${unique_repos[@]}"}; do
    if [[ "${u}" == "${r}" ]]; then seen=1; break; fi
  done
  if [[ "${seen}" -eq 0 ]]; then unique_repos+=("${r}"); fi
done

# --- 决定保留哪个 tag -------------------------------------------------------
if [[ -z "${keep}" ]]; then
  keep="$(printf '%s\n' "${tags[@]}" | sort | uniq -c | sort -rn | awk 'NR==1{print $2}')"
  distinct="$(printf '%s\n' "${tags[@]}" | sort -u | wc -l | tr -d ' ')"
  if [[ "${distinct}" -gt 1 ]]; then
    echo "[warn] .env 里有 ${distinct} 个不同的 tag，按出现最多的保留：${keep}"
    echo "       先跑 make env-sync-tag 对齐再清理会更安全。"
  fi
fi
[[ -n "${keep}" ]] || die "无法确定要保留的 tag，请用 --keep 指定"

echo "==> 保留 tag: ${keep}"
echo "==> 应用镜像 repo: ${#unique_repos[@]} 个（${ENV_FILE}）"
if [[ "${dry_run}" -eq 1 ]]; then echo "==> dry-run：只打印，不删除"; fi

deleted=0
skipped_used=0
failed=0
absent=0

for repo in "${unique_repos[@]}"; do
  # 该 repo 在本地已有的 tag（不含 <none>，悬空层不归这里管）。
  # 不能写 `docker images "${repo}"`：Docker 27.5.1 下带 registry 前缀
  # （127.0.0.1:8080/movo/...）的仓库名作为位置参数会匹配不到任何镜像，
  # --filter reference= 同样失效，脚本会误报「本地缺失」而跳过整个 repo，
  # 旧 tag 就永远删不掉。改为全量列出后用带管道分隔符的 grep -F 精确匹配
  # Repository 字段（管道避免 movo-redis 误命中 movo-redis-extra）。
  local_tags="$("${DOCKER_BIN}" images --format '{{.Repository}}|{{.Tag}}' 2>/dev/null \
    | grep -F "${repo}|" | cut -d'|' -f2 \
    | grep -v '<none>' | sort -u || true)"
  if [[ -z "${local_tags}" ]]; then
    absent=$((absent + 1))
    continue
  fi

  while IFS= read -r tag; do
    [[ -n "${tag}" ]] || continue
    if [[ "${tag}" == "${keep}" ]]; then continue; fi

    in_use="$("${DOCKER_BIN}" ps -a --filter "ancestor=${repo}:${tag}" \
      --format '{{.Names}}' 2>/dev/null | tr '\n' ' ' || true)"
    if [[ -n "${in_use// /}" ]]; then
      echo "  [skip]  ${repo}:${tag} 仍被容器使用：${in_use}"
      skipped_used=$((skipped_used + 1))
      continue
    fi

    if [[ "${dry_run}" -eq 1 ]]; then
      echo "  [plan]  docker rmi ${repo}:${tag}"
      continue
    fi

    if "${DOCKER_BIN}" rmi "${repo}:${tag}" >/dev/null 2>&1; then
      echo "  [del]   ${repo}:${tag}"
      deleted=$((deleted + 1))
    else
      echo "  [fail]  ${repo}:${tag} 删除失败（可能被其他 tag 共享同一层）"
      failed=$((failed + 1))
    fi
  done <<< "${local_tags}"
done

echo
if [[ "${dry_run}" -eq 1 ]]; then
  echo "✅ dry-run 结束（未删除任何镜像）"
else
  echo "✅ 删除 ${deleted} 个镜像；跳过 ${skipped_used} 个（占用）；失败 ${failed} 个；本地缺失 ${absent} 个 repo"
fi

[[ "${failed}" -eq 0 ]] || exit 1
