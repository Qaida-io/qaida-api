#!/usr/bin/env bash
# Адрес по коду реестра: GET /lookup.
# Новый индекс, РКА или старый индекс; вид кода определяется по самой строке.
cd "$(dirname "$0")" && . ./_env.sh

curl -sS -G "$BASE/lookup" "${AUTH[@]}" --data-urlencode "q=Z05T9X8"
