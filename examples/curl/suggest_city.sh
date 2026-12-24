#!/usr/bin/env bash
# Подсказки внутри города: GET /suggest/city. Город передается отдельным полем scope, в строку q его не клеим.
# scope обязателен: название, код КАТО или UID города.
cd "$(dirname "$0")" && . ./_env.sh

curl -sS -G "$BASE/suggest/city" "${AUTH[@]}" \
  --data-urlencode "q=туран 4" \
  --data-urlencode "scope=астана" \
  --data-urlencode "limit=3"
