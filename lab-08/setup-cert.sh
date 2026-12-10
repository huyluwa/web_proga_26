#!/bin/sh
set -eu
umask 077

directory="${1:-/tls}"
if [ -s "$directory/server.crt" ] && [ -s "$directory/server.key" ]; then
    exit 0
fi

if ! command -v openssl >/dev/null 2>&1; then
    apk add --no-cache openssl
fi
mkdir -p "$directory"
openssl req -x509 -newkey rsa:2048 -sha256 -nodes -days 30 \
    -keyout "$directory/server.key" -out "$directory/server.crt" \
    -subj '/CN=localhost' \
    -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1' \
    -addext 'extendedKeyUsage=serverAuth'
