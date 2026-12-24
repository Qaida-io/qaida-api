#!/usr/bin/env bash
# Подсказки по частичному вводу: GET /suggest.
cd "$(dirname "$0")" && . ./_env.sh

curl -sS -G "$BASE/suggest" "${AUTH[@]}" \
  --data-urlencode "q=алматы абылай х" \
  --data-urlencode "limit=3"
