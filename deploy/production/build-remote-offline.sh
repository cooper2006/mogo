#!/usr/bin/env bash
# =============================================================================
# mogo 远端原生 amd64 离线构建（docker context 路线）
# -----------------------------------------------------------------------------
# 适用场景：本机 Docker 引擎做不了 linux/amd64 交叉构建。
#   最常见的是本机引擎跑在 VM 里且内核页大小 = 16 KiB（Dory 0.4.x 实测），
#   而 amd64 用户态假定 4 KiB —— QEMU 仿真进程直接 SIGSEGV：
#     <jemalloc>: Unsupported system page size  ×3
#     run_exit=139
#   此时 `switch-base-image-arch.sh amd64` + 本地构建这条路是断的，只能改为
#   「在远端 amd64 主机上原生构建」。
#
# 与 deploy-remote-push.sh 的分工：
#   本脚本 = 只在远端生产镜像（产物留在远端 daemon，不跨机搬运）。
#   deploy-remote-push.sh = 本地已构建 → 推送到远端（本机能交叉构建时用）。
#   两者可以混用：本脚本产出的镜像同样被 push 脚本按层指纹识别为「内容一致」而跳过推送。
#
# 离线约束（本脚本存在的核心理由）：
#   远端通常是离线环境，没有可用 registry，BuildKit 无法回源解析基础镜像 digest
#   （`docker load` 灌入的镜像 RepoDigests 恒为 []，本地 image store 也无从定 digest）。
#   因此脚本把基础镜像用 `--build-context <name>=docker-image://<ref>` 作为本地
#   image-store context 传入，并把 Dockerfile 里的 FROM 改写成该 context 名 ——
#   实测解析 0.2s、零网络访问。改写后的 Dockerfile 用 `-f -`（stdin）传入，
#   **不在仓库里落任何临时文件**。
#
# 用法：
#   bash deploy/production/build-remote-offline.sh [选项] [服务名...]
#
# 选项：
#   --tag <tag>        镜像 tag（默认 latest，与 deploy-remote-push.sh 对齐）
#   --list             打印服务清单后退出
#   --dry-run          只打印将执行的 buildx 命令
#   -h, --help         本帮助
#
# 环境变量：
#   DOCKER_CONTEXT          远端 docker context（默认 mogo-remote）
#   REMOTE_IMAGE_REGISTRY   镜像名前缀（默认 127.0.0.1:8080/movo，同 push 脚本）
#   MOGO_BUILD_WORKDIR      远端构建用的构建上下文缓存（默认空 = 走 CLI 打包上传）
#
# 前置：
#   1. 远端 context 可用且为 amd64：`docker context ls` / `docker -c <ctx> version`
#   2. 远端 image store 里有 3 个基础镜像（脚本会自检，缺了会提示怎么补）
#      python:3.13-slim-bookworm / node:24-bookworm-slim / nginx:1.31.5-alpine3.24-slim
#   3. 各服务离线依赖包已生成（base-images/apt、pip-wheels、pnpm-store…），
#      否则会 fallback 到国内镜像站，离线环境下直接失败。详见
#      docs/offline-bundle-system.md
#
# 注意：
#   - **不要**为了「让 BuildKit 干净点」执行 `docker builder prune -af`：离线远端的
#     基础镜像 metadata 缓存被清后，所有 FROM 都会回源 registry 并 i/o timeout，
#     从此连 `--build-context docker-image://` 也救不回已删的解析结果。
#   - 逐个串行构建（不并行）：BuildKit v0.13.2 并发 resolve 同一 base image 时会
#     绕过本地 context 回源 registry，并行的第二、三个服务就会卡住。
# =============================================================================
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
cd "${ROOT_DIR}"

DOCKER_BIN="${DOCKER_BIN:-docker}"
DOCKER_CONTEXT="${DOCKER_CONTEXT:-mogo-remote}"
REMOTE_IMAGE_REGISTRY="${REMOTE_IMAGE_REGISTRY:-${MOGO_IMAGE_REGISTRY:-127.0.0.1:8080/movo}}"
TAG="latest"
DRY_RUN=0
LIST_ONLY=0

# 基础镜像（远端 image store 已有，用来喂 --build-context）
PYTHON_BASE="python:3.13-slim-bookworm"
NODE_BASE="node:24-bookworm-slim"
NGINX_BASE="nginx:1.31.5-alpine3.24-slim"

log()  { printf '\033[36m[build-remote]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[build-remote] 警告:\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[31m[build-remote] 错误:\033[0m %s\n' "$*" >&2; exit 1; }

usage() { sed -n '2,60p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }

# ── 服务清单：svc|构建上下文|Dockerfile|基础镜像种类 ─────────────────────────
# 与服务名/镜像名与 docker-compose.build.yml、deploy-remote-push.sh 的 APP_IMAGES 对齐。
# kind: python / node / nginx / python+node  —— 决定重写哪些 FROM
SERVICE_TABLE=(
  "gateway|deploy/docker|gateway.Dockerfile|nginx"
  "dsh-runtime-host|services/chat-api/dsh/runtime-host|Dockerfile|node"
  "admin-api|services/admin-api|Dockerfile|python"
  "chat-api|services/chat-api|Dockerfile|python"
  "sandbox-script|services/chat-api|Dockerfile.sandbox-script|python+node"
  "admin-web|apps/admin-web|Dockerfile|node"
  "user-web|apps/user-web|Dockerfile.prod|node"
  "document-api|services/document-parser|Dockerfile|python|document-parser"
  "sandbox-manager|services/sandbox-manager|Dockerfile|python"
  "sandbox-egress|services/sandbox-egress|Dockerfile|python"
)

# ── 构建参数：与 docker-compose.build.yml 的 build.args 保持一致 ─────────────
# 只列非默认/必须显式固定的项；空值同样要传（等价于覆盖掉镜像内的残留默认值）。
service_args() {
  case "$1" in
    gateway)
      printf '%s\n' "--build-arg" "MOGO_SECURITY_REFRESH="
      ;;
    dsh-runtime-host)
      printf '%s\n' "--build-arg" "PNPM_OFFLINE_INSTALL=true" \
                    "--build-arg" "MOGO_SECURITY_REFRESH="
      ;;
    admin-api)
      printf '%s\n' "--build-arg" "PIP_OFFLINE_INSTALL=true" \
                    "--build-arg" "MOGO_SECURITY_REFRESH="
      ;;
    chat-api)
      printf '%s\n' "--build-arg" "MOGO_SOURCE_REVISION=" \
                    "--build-arg" "MOGO_SOURCE_VERSION=" \
                    "--build-arg" "INSTALL_SYSTEM_DEPS_AT_BUILD=true" \
                    "--build-arg" "INSTALL_PLAYWRIGHT_AT_BUILD=true" \
                    "--build-arg" "PLAYWRIGHT_WITH_DEPS=true" \
                    "--build-arg" "APT_OFFLINE_INSTALL=true" \
                    "--build-arg" "PIP_OFFLINE_INSTALL=true" \
                    "--build-arg" "MOGO_SECURITY_REFRESH="
      ;;
    sandbox-script)
      printf '%s\n' "--build-arg" "MOGO_PIP_INDEX_URL=" \
                    "--build-arg" "MOGO_APT_MIRROR="
      ;;
    admin-web)
      printf '%s\n' "--build-arg" "VITE_BASE_PATH=/admin/" \
                    "--build-arg" "VITE_ADMIN_API_BASE_URL=/admin-api" \
                    "--build-arg" "MOGO_PREBUILT_DIST=false" \
                    "--build-arg" "PNPM_OFFLINE_INSTALL=true" \
                    "--build-arg" "MOGO_SECURITY_REFRESH="
      ;;
    user-web)
      printf '%s\n' "--build-arg" "VITE_ADMIN_WEB_URL=/admin/" \
                    "--build-arg" "MOGO_PREBUILT_DIST=false" \
                    "--build-arg" "PNPM_OFFLINE_INSTALL=true" \
                    "--build-arg" "MOGO_SECURITY_REFRESH="
      ;;
    document-api)
      printf '%s\n' "--build-arg" "INSTALL_SYSTEM_DEPS_AT_BUILD=true" \
                    "--build-arg" "INSTALL_PYTHON_DEPS_AT_BUILD=true" \
                    "--build-arg" "INSTALL_DOCLING_MODELS_AT_BUILD=true" \
                    "--build-arg" "APT_OFFLINE_INSTALL=true" \
                    "--build-arg" "PIP_OFFLINE_INSTALL=true" \
                    "--build-arg" "PYTORCH_ACCELERATOR=cpu" \
                    "--build-arg" "PYTORCH_CPU_INDEX_URL=https://mirror.sjtu.edu.cn/pytorch-wheels/cpu" \
                    "--build-arg" "MOGO_HF_ENDPOINT=https://hf-mirror.com" \
                    "--build-arg" "MOGO_HF_TIMEOUT=120" \
                    "--build-arg" "MOGO_SECURITY_REFRESH="
      ;;
    sandbox-manager)
      printf '%s\n' "--build-arg" "MOGO_PIP_INDEX_URL=" \
                    "--build-arg" "PIP_OFFLINE_INSTALL=true"
      ;;
    sandbox-egress)
      : # 无构建参数
      ;;
  esac
}

# ── 参数解析 ────────────────────────────────────────────────────────────────
TARGETS=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --tag)        TAG="${2:?--tag 需要值}"; shift 2 ;;
    --list)       LIST_ONLY=1; shift ;;
    --dry-run)    DRY_RUN=1; shift ;;
    -h|--help)    usage; exit 0 ;;
    -*)           die "未知选项: $1（--help 查看用法）" ;;
    *)            TARGETS+=("$1"); shift ;;
  esac
done

if [[ ${LIST_ONLY} -eq 1 ]]; then
  printf '%-20s %-42s %-28s %s\n' "服务" "构建上下文" "Dockerfile" "镜像名"
  for entry in "${SERVICE_TABLE[@]}"; do
    IFS='|' read -r svc ctx df kind img <<< "${entry}"
    printf '%-20s %-42s %-28s %s\n' "${svc}" "${ctx}" "${df}" "${img:-${svc}}"
  done
  exit 0
fi

# ── 选中要构建的服务 ────────────────────────────────────────────────────────
SELECTED=()
if [[ ${#TARGETS[@]} -eq 0 ]]; then
  SELECTED=("${SERVICE_TABLE[@]}")
else
  for want in "${TARGETS[@]}"; do
    found=""
    for entry in "${SERVICE_TABLE[@]}"; do
      case "${entry}" in
        "${want}|"*) found="${entry}"; break ;;
      esac
    done
    [[ -n "${found}" ]] || die "未知服务: ${want}（--list 查看清单）"
    SELECTED+=("${found}")
  done
fi

# ── 前置自检 ────────────────────────────────────────────────────────────────
DC=("${DOCKER_BIN}" --context "${DOCKER_CONTEXT}")

log "远端 context : ${DOCKER_CONTEXT}"
log "镜像前缀     : ${REMOTE_IMAGE_REGISTRY}"
log "镜像 tag     : ${TAG}"
log "构建服务数   : ${#SELECTED[@]}"

if ! "${DC[@]}" version --format '{{.Server.Version}}' >/dev/null 2>&1; then
  die "远端 context ${DOCKER_CONTEXT} 不可用。先跑 deploy/production/deploy-remote-push.sh 创建它。"
fi

ARCH="$("${DC[@]}" version --format '{{.Server.Arch}}' 2>/dev/null || echo '?')"
log "远端架构     : ${ARCH}"
[[ "${ARCH}" == "amd64" ]] || warn "远端架构为 ${ARCH}，本脚本假定 amd64 原生构建"

MISSING_BASES=()
for base in "${PYTHON_BASE}" "${NODE_BASE}" "${NGINX_BASE}"; do
  if "${DC[@]}" image inspect "${base}" >/dev/null 2>&1; then
    log "  ✓ 基础镜像 ${base}"
  else
    MISSING_BASES+=("${base}")
    warn "  ✗ 基础镜像缺失: ${base}"
  fi
done
if [[ ${#MISSING_BASES[@]} -gt 0 ]]; then
  die "远端缺基础镜像，无法离线构建。
     补法：在能联网的一侧准备这些镜像的 tar，导入远端 image store：
       docker -c ${DOCKER_CONTEXT} load -i <base>.tar
     或用 deploy/production/deploy-remote-push.sh 的 BASE_IMAGES 推送档（本地有 amd64 基础镜像时）。"
fi

# ── FROM 改写（落到 mktemp，不污染仓库）─────────────────────────────────────
WORKDIR="$(mktemp -d "${TMPDIR:-/tmp}/mogo-remote-build.XXXXXX")"
cleanup() { rm -rf "${WORKDIR}"; }
trap cleanup EXIT

rewrite_from() { # $1=源 Dockerfile  $2=目标文件  $3=kind
  local src="$1" dst="$2" kind="$3" fallback
  case "${kind}" in
    node)        fallback="node-base" ;;
    nginx)       fallback="nginx-base" ;;
    *)           fallback="python-base" ;;
  esac
  sed -E \
    -e 's|^FROM python:3\.13-slim-bookworm|FROM python-base|' \
    -e 's|^FROM node:24-bookworm-slim|FROM node-base|' \
    -e 's|^FROM nginx:1\.31\.5-alpine3\.24-slim|FROM nginx-base|' \
    -e "s|\\\$\{BASE_IMAGE\}|${fallback}|g" \
    "${src}" > "${dst}"
  printf '%s' "$(grep -cE '^FROM (python-base|node-base|nginx-base)' "${dst}")"
}

# ── 逐个串行构建 ────────────────────────────────────────────────────────────
BUILT=()
declare -A IMAGE_OF=()
FAILED=()
START_ALL="$(date '+%s')"

for entry in "${SELECTED[@]}"; do
  IFS='|' read -r svc ctx df kind img <<< "${entry}"
  # 镜像名可与服务名不同：services/document-parser 产出的是 document-parser 镜像
  # （与 docker-compose.yml 的 MOGO_DOCUMENT_API_IMAGE、deploy-remote-push.sh 的
  #  APP_IMAGES 对齐），不写第 5 字段时镜像名回落为服务名。
  [[ -n "${img}" ]] || img="${svc}"
  df_path="${ctx}/${df}"
  [[ -f "${df_path}" ]] || die "找不到 Dockerfile: ${df_path}"

  rewritten="${WORKDIR}/Dockerfile.${svc}"
  n_from="$(rewrite_from "${df_path}" "${rewritten}" "${kind}")"
  log "──────── [${svc}] 开始 $(date '+%F %T')，改写 ${n_from} 处 FROM"

  mapfile -t ARGS < <(service_args "${svc}")

  CMD=("${DC[@]}" buildx build
       --build-context "python-base=docker-image://${PYTHON_BASE}"
       --build-context "node-base=docker-image://${NODE_BASE}"
       --build-context "nginx-base=docker-image://${NGINX_BASE}"
       --load
       -t "${REMOTE_IMAGE_REGISTRY}/${img}:${TAG}"
       --progress=plain)
  # 构建参数必须排在位置参数（构建目录）之前，否则会被当成额外路径
  [[ ${#ARGS[@]} -gt 0 ]] && CMD+=("${ARGS[@]}")
  CMD+=(-f - "${ctx}")

  if [[ ${DRY_RUN} -eq 1 ]]; then
    printf '  (dry-run) %s < %s\n' "${CMD[*]}" "${rewritten}"
    BUILT+=("${svc}")
    IMAGE_OF[${svc}]="${img}"
    continue
  fi

  if "${CMD[@]}" < "${rewritten}"; then
    log "──────── [${svc}] 成功 $(date '+%F %T')"
    BUILT+=("${svc}")
    IMAGE_OF[${svc}]="${img}"
  else
    warn "──────── [${svc}] 失败 $(date '+%F %T')"
    FAILED+=("${svc}")
    # 串行链上后续服务多半依赖同一基础镜像解析，继续跑只会连锁失败
    die "构建 ${svc} 失败，已中止（先修这一个再续跑剩余服务）"
  fi
done

ELAPSED=$(( $(date '+%s') - START_ALL ))
log "════════ 完成：成功 ${#BUILT[@]} / 失败 ${#FAILED[@]}，耗时 $((ELAPSED / 60))m$((ELAPSED % 60))s"

if [[ ${DRY_RUN} -eq 0 ]]; then
  log "产物架构校验："
  for svc in "${BUILT[@]}"; do
    img="${IMAGE_OF[${svc}]:-${svc}}"
    ref="${REMOTE_IMAGE_REGISTRY}/${img}:${TAG}"
    printf '  %-45s %s\n' "${ref}" \
      "$("${DC[@]}" image inspect "${ref}" --format '{{.Architecture}} {{.Created}}' 2>/dev/null || echo 'MISSING')"
  done
  log "下一步：docker -c ${DOCKER_CONTEXT} compose ... up -d（或跑 deploy-remote-push.sh 的 --check 做运行态校验）"
fi
