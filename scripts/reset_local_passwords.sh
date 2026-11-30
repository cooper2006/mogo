#!/usr/bin/env bash
#
# reset_local_passwords.sh — reset local-development login passwords.
#
# Why this exists
# ---------------
# Password hashes are one-way (PBKDF2-HMAC-SHA256, 120k rounds), so a lost
# password can only be restored by writing a fresh hash. That is exactly what
# happens after the SDD merge: the management console lives in the ``mogo_dev``
# database while the accounts were created in the legacy ``gragentic`` one, and
# the operator no longer remembers the password that the setup wizard asked
# for. The symptom is a bare ``401 Invalid username or password`` even though
# the account, tenant and status are all healthy.
#
# This script resets the credentials of the three local accounts:
#
#   * ``admin``      — tenant administrator (admin-api, ``admin_accounts``)
#   * ``platform``   — platform super-admin (admin-api, ``admin_accounts``)
#   * ``zhujunfeng`` — employee end user (chat-api, ``end_users``)
#
# Each hash is produced by the *service's own* ``hash_password`` helper, run
# inside the running container, so the stored value is byte-identical to what
# the service would have written itself (both admin-api and chat-api use
# PBKDF2-HMAC-SHA256 with 120000 rounds and a 16-byte hex salt).
#
# Backend support
# ---------------
# Writes go through each service's own ``app.core.db`` facade (``init_backend``
# + ``get_db``), which dispatches to MongoDB or PanWeiDB by ``MOGO_DATA_BACKEND``.
# No ``mongo`` container is required when the backend is PanWeiDB.
#
# The legacy ``gragentic`` database is updated as well *when MongoDB is the
# backend and the mongo container is running*: it is the source of
# ``migrate_movo_tenant.sh``, so a later re-run would otherwise copy the stale
# hash back over the fresh one. Under PanWeiDB there is no legacy Mongo
# database, so that step is skipped automatically.
#
# Dry-run by default: pass --apply to write.
#
# Usage
# -----
#   scripts/reset_local_passwords.sh --password 'Secret#1234'            # dry-run
#   scripts/reset_local_passwords.sh --password 'Secret#1234' --apply    # write
#   MOGO_RESET_PASSWORD='Secret#1234' scripts/reset_local_passwords.sh --apply
#
# The password is piped to the containers over stdin, never on a command line.
#
# Exit status: 0 on success, 1 on error.
#
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

DOCKER_BIN="${DOCKER_BIN:-docker}"
MONGO_SERVICE="${MOGO_MONGO_SERVICE:-mongo}"
ADMIN_API_SERVICE="${MOGO_ADMIN_API_SERVICE:-admin-api}"
CHAT_API_SERVICE="${MOGO_CHAT_API_SERVICE:-chat-api}"
TARGET_DB="${MOGO_RESET_TARGET_DB:-mogo_dev}"
LEGACY_DB="${MOGO_RESET_LEGACY_DB:-gragentic}"
TENANT_ID="${MOGO_RESET_TENANT_ID:-bonc-56e1ceaab0b0f60100c07b08}"
PLATFORM_TENANT_ID="__platform__"
END_USER_LOGIN_NAME="${MOGO_RESET_END_USER:-zhujunfeng}"
PASSWORD="${MOGO_RESET_PASSWORD:-}"
APPLY=false

usage() {
  sed -n '3,48p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --password) PASSWORD="${2:?--password requires a value}"; shift ;;
    --target-db) TARGET_DB="${2:?--target-db requires a name}"; shift ;;
    --legacy-db) LEGACY_DB="${2:?--legacy-db requires a name}"; shift ;;
    --tenant-id) TENANT_ID="${2:?--tenant-id requires a value}"; shift ;;
    --apply) APPLY=true ;;
    -h|--help) usage; exit 0 ;;
    *) printf 'Unknown argument: %s\n\n' usage >&2; exit 2 ;;
  esac
  shift
done

if [[ -z "${PASSWORD}" ]]; then
  printf 'Enter the new password (input hidden): '
  read -r -s PASSWORD
  printf '\n'
fi

if [[ -z "${PASSWORD}" ]]; then
  printf 'Error: no password supplied.\n' >&2
  exit 2
fi

# Only the two application services are mandatory. The mongo container is
# optional (PanWeiDB mode does not run it).
for service in "${ADMIN_API_SERVICE}" "${CHAT_API_SERVICE}"; do
  if [[ -z "$(${DOCKER_BIN} compose ps -q "${service}" 2>/dev/null || true)" ]]; then
    printf 'Error: compose service "%s" is not running.\n' "${service}" >&2
    exit 1
  fi
done

# Read the backend from the running admin-api container (single source of
# truth), not from the host .env: `./mogo up/build` derive their env from git
# HEAD while .env may lag behind.
DATA_BACKEND="$(${DOCKER_BIN} compose exec -T "${ADMIN_API_SERVICE}" python -c \
  'from app.core.config import settings; print(settings.effective_data_backend)' \
  | tr -d '[:space:]')"

RUN_LEGACY=false
if [[ "${DATA_BACKEND}" == "mongo" ]] && \
   [[ -n "$(${DOCKER_BIN} compose ps -q "${MONGO_SERVICE}" 2>/dev/null || true)" ]]; then
  RUN_LEGACY=true
fi

printf 'Backend         : %s\n' "${DATA_BACKEND}"
printf 'Target database : %s\n' "${TARGET_DB}"
printf 'Tenant          : %s\n' "${TENANT_ID}"
printf 'Accounts        : admin, platform, %s\n' "${END_USER_LOGIN_NAME}"
printf 'Legacy mongo db : %s\n' "$([[ "${RUN_LEGACY}" == true ]] && echo "${LEGACY_DB}" || echo 'skipped')"
if [[ "${APPLY}" == true ]]; then
  printf 'Mode            : APPLY (writes)\n\n'
else
  printf 'Mode            : DRY-RUN (nothing is written)\n\n'
fi

# ── 1. Hash the password with each service's own helper ────────────────────
# The password travels over stdin so it never shows up in `ps` output.
admin_hashes="$(
  printf '%s' "${PASSWORD}" | ${DOCKER_BIN} compose exec -T "${ADMIN_API_SERVICE}" python -c '
import json, sys
from app.core.security import hash_password

password = sys.stdin.read()
out = {}
for username in ("admin", "platform"):
    digest, salt = hash_password(password)
    out[username] = {"hash": digest, "salt": salt}
print(json.dumps(out))
'
)"

end_user_hash="$(
  printf '%s' "${PASSWORD}" | ${DOCKER_BIN} compose exec -T "${CHAT_API_SERVICE}" python -c '
import json, sys
from app.core.end_user_auth import hash_password

password = sys.stdin.read()
digest, salt = hash_password(password)
print(json.dumps({"hash": digest, "salt": salt}))
'
)"

# ── 2. Write the hashes through each service's own db facade ───────────────
# Works for MongoDB and PanWeiDB: init_backend() + get_db() dispatch by
# MOGO_DATA_BACKEND inside the container.
${DOCKER_BIN} compose exec -T \
  -e MOGO_RESET_TENANT_ID="${TENANT_ID}" \
  -e MOGO_RESET_PLATFORM_TENANT_ID="${PLATFORM_TENANT_ID}" \
  -e MOGO_RESET_ADMIN_HASHES="${admin_hashes}" \
  -e MOGO_RESET_APPLY="${APPLY}" \
  "${ADMIN_API_SERVICE}" python - <<'PY'
import asyncio, json, os, sys
from app.core.db import init_backend, get_db

tenant_id = os.environ["MOGO_RESET_TENANT_ID"]
platform_tenant_id = os.environ["MOGO_RESET_PLATFORM_TENANT_ID"]
hashes = json.loads(os.environ["MOGO_RESET_ADMIN_HASHES"])
apply = os.environ["MOGO_RESET_APPLY"] == "true"


async def main():
    await init_backend()
    db = get_db()
    targets = [
        ("admin", tenant_id),
        ("platform", platform_tenant_id),
    ]
    for username, tid in targets:
        flt = {"username": username, "tenant_id": tid}
        doc = await db["admin_accounts"].find_one(flt)
        if doc is None:
            print(f"  MISS  admin_accounts {flt}")
            continue
        creds = hashes[username]
        same = doc.get("password_hash") == creds["hash"] and doc.get("password_salt") == creds["salt"]
        print(f"  {'SAME' if same else 'SET '}  admin_accounts {flt}")
        if apply and not same:
            from datetime import datetime, timezone
            await db["admin_accounts"].update_one(flt, {"$set": {
                "password_hash": creds["hash"],
                "password_salt": creds["salt"],
                "updated_at": datetime.now(timezone.utc),
            }})
            print(f"        written (hash={creds['hash'][:12]}…, salt={creds['salt'][:8]}…)")


asyncio.run(main())
PY

${DOCKER_BIN} compose exec -T \
  -e MOGO_RESET_END_USER="${END_USER_LOGIN_NAME}" \
  -e MOGO_RESET_END_USER_HASH="${end_user_hash}" \
  -e MOGO_RESET_APPLY="${APPLY}" \
  "${CHAT_API_SERVICE}" python - <<'PY'
import asyncio, json, os
from app.core.db import init_backend, get_db

login_name = os.environ["MOGO_RESET_END_USER"]
creds = json.loads(os.environ["MOGO_RESET_END_USER_HASH"])
apply = os.environ["MOGO_RESET_APPLY"] == "true"


async def main():
    await init_backend()
    db = get_db()
    flt = {"login_name": login_name}
    doc = await db["end_users"].find_one(flt)
    if doc is None:
        print(f"  MISS  end_users {flt}")
        return
    same = doc.get("password_hash") == creds["hash"] and doc.get("password_salt") == creds["salt"]
    print(f"  {'SAME' if same else 'SET '}  end_users {flt}")
    if apply and not same:
        from datetime import datetime, timezone
        await db["end_users"].update_one(flt, {"$set": {
            "password_hash": creds["hash"],
            "password_salt": creds["salt"],
            "updated_at": datetime.now(timezone.utc),
        }})
        print(f"        written (hash={creds['hash'][:12]}…, salt={creds['salt'][:8]}…)")


asyncio.run(main())
PY

# ── 3. Legacy mongo database (only when backend is mongo and mongo is up) ──
if [[ "${RUN_LEGACY}" == true ]]; then
  printf '\n── legacy database (prevents migrate_movo_tenant.sh from restoring stale hashes) ──\n'
  ${DOCKER_BIN} compose exec -T \
    -e MOGO_RESET_LEGACY_DB="${LEGACY_DB}" \
    -e MOGO_RESET_ADMIN_HASHES="${admin_hashes}" \
    -e MOGO_RESET_END_USER="${END_USER_LOGIN_NAME}" \
    -e MOGO_RESET_END_USER_HASH="${end_user_hash}" \
    -e MOGO_RESET_APPLY="${APPLY}" \
    "${MONGO_SERVICE}" mongosh --quiet --file /dev/stdin <<'JS'
const legacy = db.getSiblingDB(process.env.MOGO_RESET_LEGACY_DB);
const adminHashes = JSON.parse(process.env.MOGO_RESET_ADMIN_HASHES);
const endUserHash = JSON.parse(process.env.MOGO_RESET_END_USER_HASH);
const endUser = process.env.MOGO_RESET_END_USER;
const apply = process.env.MOGO_RESET_APPLY === "true";

function applyOne(collection, filter, creds) {
  const doc = legacy.getCollection(collection).findOne(filter);
  if (!doc) {
    print(`  MISS  ${collection} ${JSON.stringify(filter)}`);
    return;
  }
  const same = doc.password_hash === creds.hash && doc.password_salt === creds.salt;
  print(`  ${same ? "SAME" : "SET "}  ${collection} ${JSON.stringify(filter)}`);
  if (!apply || same) return;
  legacy.getCollection(collection).updateOne(filter, {
    $set: { password_hash: creds.hash, password_salt: creds.salt, updated_at: new Date() },
  });
  print(`        written (hash=${creds.hash.slice(0, 12)}…, salt=${creds.salt.slice(0, 8)}…)`);
}

applyOne("admin_accounts", { username: "admin" }, adminHashes.admin);
applyOne("end_users", { login_name: endUser }, endUserHash);
JS
fi

if [[ "${APPLY}" != true ]]; then
  printf '\nDry-run only. Re-run with --apply to write.\n'
else
  printf '\nPasswords updated.\n'
fi
