#!/usr/bin/env bash
set -Eeuo pipefail

# Guard: the base-image discovery list must cover every build target.
#
# deploy/cli/base-images.sh holds MOGO_BASE_IMAGE_DOCKERFILES, the list of
# Dockerfiles mogo_base_images() parses for FROM lines. It feeds two things:
# the base images an offline build has to have locally, and the image list
# exported into base-images/images/<arch>/manifest.txt.
#
# A build target whose Dockerfile is missing from that list does not fail the
# build. The base image it needs simply becomes invisible: it is never pulled
# for an offline build and never lands in the exported manifest, so the gap
# only surfaces later as a pull failure against an unreachable registry.
#
# That is exactly how python:3.10-slim-bookworm stayed out of the bundle:
# services/sandbox-manager, services/sandbox-egress and
# services/chat-api/Dockerfile.sandbox-script were all built from it, and none
# of them was listed.
#
# This script fails when the two sides drift apart in either direction:
#   - a build target whose Dockerfile is not in the list (missing coverage)
#   - a listed Dockerfile that no build target uses (stale entry)
#
# Usage: bash scripts/check_base_image_discovery.sh

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

export DOCKER_BIN="${DOCKER_BIN:-docker}"
export ROOT_DIR

# shellcheck source=../deploy/cli/base-images.sh
source "${ROOT_DIR}/deploy/cli/base-images.sh"

compose_cmd=(docker compose -f docker-compose.yml -f docker-compose.build.yml)

# Every service that carries a build definition, resolved by compose itself so
# the answer follows the file rather than a hand-maintained copy. The compose
# profiles are enabled because the sandbox targets are profile-gated and would
# otherwise be invisible here too.
resolved="$(
  COMPOSE_PROFILES=sandbox,sandbox-image "${compose_cmd[@]}" config --format json 2>/dev/null \
    | python3 -c '
import json, os, sys
cfg = json.load(sys.stdin)
root = sys.argv[1]
seen = set()
for name, svc in sorted(cfg.get("services", {}).items()):
    build = svc.get("build")
    if not build:
        continue
    context = build.get("context") or "."
    dockerfile = build.get("dockerfile") or "Dockerfile"
    # Compose reports absolute paths; the list under test is repo-relative.
    path = os.path.relpath(os.path.join(context, dockerfile), root)
    if path.startswith(".."):
        raise SystemExit(f"Build target {name} is outside the repo: {path}")
    if path in seen:
        continue
    seen.add(path)
    print(path)
' "${ROOT_DIR}"
)" || {
  printf 'Error: could not resolve build targets from docker-compose.build.yml\n' >&2
  exit 1
}

[[ -n "${resolved}" ]] || {
  printf 'Error: compose resolved no build targets; the check would be vacuous.\n' >&2
  exit 1
}

expected="$(printf '%s\n' "${resolved}" | sort)"
actual="$(printf '%s\n' "${MOGO_BASE_IMAGE_DOCKERFILES[@]}" | sort)"

missing="$(comm -23 <(printf '%s\n' "${expected}") <(printf '%s\n' "${actual}") || true)"
stale="$(comm -13 <(printf '%s\n' "${expected}") <(printf '%s\n' "${actual}") || true)"

failed=0

if [[ -n "${missing}" ]]; then
  printf 'Base-image discovery is missing build target(s):\n' >&2
  while IFS= read -r item; do
    [[ -n "${item}" ]] || continue
    printf '  - %s\n' "${item}" >&2
  done <<<"${missing}"
  printf '\nAdd them to MOGO_BASE_IMAGE_DOCKERFILES in deploy/cli/base-images.sh,\n' >&2
  printf 'otherwise their base images never reach the offline bundle.\n' >&2
  failed=1
fi

if [[ -n "${stale}" ]]; then
  printf 'Base-image discovery lists Dockerfile(s) no build target uses:\n' >&2
  while IFS= read -r item; do
    [[ -n "${item}" ]] || continue
    printf '  - %s\n' "${item}" >&2
  done <<<"${stale}"
  failed=1
fi

if [[ "${failed}" -eq 0 ]]; then
  printf 'Base-image discovery covers all %s build target Dockerfile(s).\n' \
    "$(printf '%s\n' "${expected}" | grep -c .)"
fi

exit "${failed}"
