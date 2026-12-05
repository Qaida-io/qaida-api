#!/usr/bin/env bash
# Подсказки с короткой подписью: GET /suggest/compact.
# Те же подсказки, что у /suggest, но text_ru и text_kz без «Республика Казахстан» и с короткими типами. У демо такой ручки нет.
cd "$(dirname "$0")" && . ./_env.sh
if [ -z "$QAIDA_API_KEY" ]; then echo "Задайте QAIDA_API_KEY: у /suggest/compact нет демо-варианта" >&2; exit 1; fi

curl -sS -G "$BASE/suggest/compact" "${AUTH[@]}" \
  --data-urlencode "q=алматы абылай х" \
  --data-urlencode "limit=3"
