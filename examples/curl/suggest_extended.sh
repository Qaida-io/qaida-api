#!/usr/bin/env bash
# Подсказки с поиском по стране: GET /suggest/extended.
# Города в строке нет: улицы и дома берутся по всей стране. Блок search есть в каждом ответе.
cd "$(dirname "$0")" && . ./_env.sh

curl -sS -G "$BASE/suggest/extended" "${AUTH[@]}" \
  --data-urlencode "q=достык 8" \
  --data-urlencode "limit=3"
