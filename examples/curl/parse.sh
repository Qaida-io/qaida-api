#!/usr/bin/env bash
# Разбор адреса: GET /parse.
# Кириллицу кодируйте: curl делает это сам с --data-urlencode при -G.
cd "$(dirname "$0")" && . ./_env.sh

curl -sS -G "$BASE/parse" "${AUTH[@]}" \
  --data-urlencode "q=астана кабанбай батыра 11/5" \
  --data-urlencode "top_k=1"

echo
# Город известен заранее — передайте его в scope, а не склеивайте со строкой:
curl -sS -G "$BASE/parse" "${AUTH[@]}" \
  --data-urlencode "q=достык 89б" \
  --data-urlencode "scope=алматы" \
  --data-urlencode "top_k=1"
