#!/usr/bin/env bash
# Разбор адреса внутри города: GET /parse/city. Город передается отдельным полем scope, в строку q его не клеим.
# scope обязателен: название, код КАТО или UID города. У демо такой ручки нет.
cd "$(dirname "$0")" && . ./_env.sh
if [ -z "$QAIDA_API_KEY" ]; then echo "Задайте QAIDA_API_KEY: у /parse/city нет демо-варианта" >&2; exit 1; fi

curl -sS -G "$BASE/parse/city" "${AUTH[@]}" \
  --data-urlencode "q=проспект туран 46а" \
  --data-urlencode "scope=астана" \
  --data-urlencode "top_k=1"
