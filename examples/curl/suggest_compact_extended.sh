#!/usr/bin/env bash
# Подсказки по стране с короткой подписью: GET /suggest/compact/extended.
# То же, что /suggest/extended, но text_ru и text_kz короткие, как у /suggest/compact. У демо такой ручки нет.
cd "$(dirname "$0")" && . ./_env.sh
if [ -z "$QAIDA_API_KEY" ]; then echo "Задайте QAIDA_API_KEY: у /suggest/compact/extended нет демо-варианта" >&2; exit 1; fi

curl -sS -G "$BASE/suggest/compact/extended" "${AUTH[@]}" \
  --data-urlencode "q=достык 8" \
  --data-urlencode "limit=3"
