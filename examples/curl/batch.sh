#!/usr/bin/env bash
# Пакетный разбор до 100 адресов: POST /parse/batch.
# Нужен ключ с отдельным правом на пакетную обработку (без права — 403); у демо такой ручки нет.
cd "$(dirname "$0")" && . ./_env.sh
if [ -z "$QAIDA_API_KEY" ]; then echo "Задайте QAIDA_API_KEY: у /parse/batch нет демо-варианта" >&2; exit 1; fi

curl -sS "$BASE/parse/batch" "${AUTH[@]}" \
  -H "Content-Type: application/json" \
  -d '{"addresses": ["достык 89б", "астана кабанбай батыра 11/5"], "scope": "алматы"}'
