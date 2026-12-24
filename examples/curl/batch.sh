#!/usr/bin/env bash
# Пакетный разбор до 100 адресов: POST /parse/batch.
# Нужен ключ с отдельным правом на пакетную обработку (без права — 403).
cd "$(dirname "$0")" && . ./_env.sh

curl -sS "$BASE/parse/batch" "${AUTH[@]}" \
  -H "Content-Type: application/json" \
  -d '{"addresses": ["достык 89б", "астана кабанбай батыра 11/5"], "scope": "алматы"}'
