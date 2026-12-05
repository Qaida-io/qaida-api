#!/usr/bin/env bash
# Здания рядом с точкой: GET /nearby (без ключа — /demo/nearby, не больше 5 зданий).
# Порядок — широта, долгота (в ответе point наоборот: [lon, lat]).
cd "$(dirname "$0")" && . ./_env.sh

curl -sS -G "$BASE$PREFIX/nearby" "${AUTH[@]}" \
  -d lat=51.14006 -d lon=71.4133 -d limit=2 -d radius_m=100
