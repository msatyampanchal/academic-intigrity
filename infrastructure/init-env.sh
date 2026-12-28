#!/usr/bin/env bash
# Creates .env from .env.example with fresh secrets. Never overwrites an existing file.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -e .env ]]; then
  echo ".env already exists; leaving it alone." >&2
  exit 1
fi
umask 077
jwt=$(openssl rand -hex 32)
key=$(openssl rand -base64 32)
sed -e "s|^JWT_SECRET=__GENERATE__|JWT_SECRET=${jwt}|" -e "s|^MASTER_KEYS=__GENERATE__|MASTER_KEYS=k1:${key}|" .env.example >.env
echo "Created .env. Back up MASTER_KEYS: stored manuscripts cannot be read without it."
