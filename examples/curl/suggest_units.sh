#!/usr/bin/env bash
# Подсказки квартир: GET /suggest с units=true. Когда в вводе есть «кв» и дом найден, в списке kind=apartment.
# В подсказках units по умолчанию false.
cd "$(dirname "$0")" && . ./_env.sh

curl -sS -G "$BASE/suggest" "${AUTH[@]}" \
  --data-urlencode "q=астана проспект туран 46а кв 1" \
  --data-urlencode "units=true" \
  --data-urlencode "limit=5"
