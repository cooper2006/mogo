#!/usr/bin/env bash

# Image registry selection also selects defaults for Skill dependency downloads.
# Explicit process or .env settings always take precedence.
movo_configure_dependency_sources() {
  if [[ -n "${MOGO_MIRROR:-}" ]]; then
    MOGO_DEPENDENCY_MIRROR="${MOGO_MIRROR}"
    export MOGO_DEPENDENCY_MIRROR
  fi
  [[ "${MOGO_MIRROR:-global}" == cn ]] || return 0

  if [[ -z "${MOGO_PIP_INDEX_URL:-}" && -z "$(dotenv_value MOGO_PIP_INDEX_URL)" ]]; then
    MOGO_PIP_INDEX_URL="https://mirrors.aliyun.com/pypi/simple"
    export MOGO_PIP_INDEX_URL
  fi
  if [[ -z "${MOGO_NPM_REGISTRY:-}" && -z "$(dotenv_value MOGO_NPM_REGISTRY)" ]]; then
    MOGO_NPM_REGISTRY="https://registry.npmmirror.com"
    export MOGO_NPM_REGISTRY
  fi
}
