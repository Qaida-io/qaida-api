#!/usr/bin/env bash
# Подсказки по частичному вводу: GET /suggest (без ключа — /demo/suggest).
cd "$(dirname "$0")" && . ./_env.sh

curl -sS -G "$BASE$PREFIX/suggest" "${AUTH[@]}" \
  --data-urlencode "q=алматы абылай х" \
  --data-urlencode "limit=3"
