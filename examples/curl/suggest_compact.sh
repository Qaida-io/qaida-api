#!/usr/bin/env bash
# Подсказки с короткой подписью: GET /suggest/compact.
# Те же подсказки, что у /suggest, но text_ru и text_kz без «Республика Казахстан» и с короткими типами. У демо такой ручки нет.
cd "$(dirname "$0")" && . ./_env.sh

curl -sS -G "$BASE/suggest/compact" "${AUTH[@]}" \
  --data-urlencode "q=алматы абылай х" \
  --data-urlencode "limit=3"
