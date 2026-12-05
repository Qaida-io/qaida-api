#!/usr/bin/env bash
# Разбор адреса с поиском по стране: GET /parse/extended (без ключа — /demo/parse/extended).
# Города в строке нет: улицу «Достык» ищем по всей стране. Блок search в ответе показывает, как прочитана строка.
cd "$(dirname "$0")" && . ./_env.sh

curl -sS -G "$BASE$PREFIX/parse/extended" "${AUTH[@]}" \
  --data-urlencode "q=достык 8" \
  --data-urlencode "top_k=3"
