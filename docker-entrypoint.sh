#!/bin/sh
# Runs automatically before nginx starts (nginx's own entrypoint executes
# every script in /docker-entrypoint.d/).
set -eu

: "${ADMIN_USER:?ADMIN_USER must be set (see .env.example)}"
: "${ADMIN_PASSWORD:?ADMIN_PASSWORD must be set (see .env.example)}"

printf '%s:%s\n' "$ADMIN_USER" "$(openssl passwd -apr1 "$ADMIN_PASSWORD")" > /etc/nginx/.htpasswd
