#!/usr/bin/env bash
# Подсказки по стране с короткой подписью: GET /suggest/compact/extended.
# То же, что /suggest/extended, но text_ru и text_kz короткие, как у /suggest/compact.
cd "$(dirname "$0")" && . ./_env.sh

curl -sS -G "$BASE/suggest/compact/extended" "${AUTH[@]}" \
  --data-urlencode "q=достык 8" \
  --data-urlencode "limit=3"
