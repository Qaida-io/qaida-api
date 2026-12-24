#!/usr/bin/env bash
# Разбор с дополнительными данными: GET /parse с include=prices,building_info,apartment.
# prices — цены за м², building_info — год и этажность, apartment — узел квартиры в hierarchy.
# Поля по дополнительному доступу (п. 3.6 Условий) без него приходят строкой "*****".
cd "$(dirname "$0")" && . ./_env.sh

curl -sS -G "$BASE/parse" "${AUTH[@]}" \
  --data-urlencode "q=астана проспект туран 46а кв 12" \
  --data-urlencode "include=prices,building_info,apartment" \
  --data-urlencode "top_k=1"
