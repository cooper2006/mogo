#!/usr/bin/env bash
# SEC-20261214-10: local deployment env files must not be group/other accessible.
# CI checkouts do not contain these files; absent paths are skipped.
set -euo pipefail

status=0
for path in .env deploy/production/remote.env; do
  if [ ! -e "$path" ]; then
    echo "SKIP $path (absent)"
    continue
  fi

  mode="$(stat -c '%a' "$path" 2>/dev/null || stat -f '%Lp' "$path")"
  extra="$(( 8#$mode & 077 ))"
  if [ "$extra" -eq 0 ]; then
    echo "OK $path mode=$mode"
  else
    echo "ERROR $path mode=$mode is accessible beyond the owner; run: chmod 600 $path"
    status=1
  fi
done

exit "$status"
