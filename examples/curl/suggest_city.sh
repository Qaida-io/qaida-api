#!/usr/bin/env bash
# Подсказки внутри города: GET /suggest/city. Город передается отдельным полем scope, в строку q его не клеим.
# scope обязателен: название, код КАТО или UID города. У демо такой ручки нет.
cd "$(dirname "$0")" && . ./_env.sh
if [ -z "$QAIDA_API_KEY" ]; then echo "Задайте QAIDA_API_KEY: у /suggest/city нет демо-варианта" >&2; exit 1; fi

curl -sS -G "$BASE/suggest/city" "${AUTH[@]}" \
  --data-urlencode "q=туран 4" \
  --data-urlencode "scope=астана" \
  --data-urlencode "limit=3"
