#!/usr/bin/env bash
# Разбор адреса внутри города: GET /parse/city. Город передается отдельным полем scope, в строку q его не клеим.
# scope обязателен: название, код КАТО или UID города.
cd "$(dirname "$0")" && . ./_env.sh

curl -sS -G "$BASE/parse/city" "${AUTH[@]}" \
  --data-urlencode "q=проспект туран 46а" \
  --data-urlencode "scope=астана" \
  --data-urlencode "top_k=1"
