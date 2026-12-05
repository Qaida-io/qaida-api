#!/usr/bin/env bash
# Подсказки квартир: GET /suggest с units=true. Когда в вводе есть «кв» и дом найден, в списке kind=apartment.
# В подсказках units по умолчанию false. У демо параметра units нет.
cd "$(dirname "$0")" && . ./_env.sh
if [ -z "$QAIDA_API_KEY" ]; then echo "Задайте QAIDA_API_KEY: у параметра units нет демо-варианта" >&2; exit 1; fi

curl -sS -G "$BASE/suggest" "${AUTH[@]}" \
  --data-urlencode "q=астана проспект туран 46а кв 1" \
  --data-urlencode "units=true" \
  --data-urlencode "limit=5"
