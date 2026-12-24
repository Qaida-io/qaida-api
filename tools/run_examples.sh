#!/usr/bin/env bash
# Запускает примеры и рецепты. Два режима:
#   tools/run_examples.sh stub   (по умолчанию) локальная заглушка tools/stub_api.py: к боевому API ни одного запроса.
#                                Так проверяют pull request, push и любые локальные пробы.
#   tools/run_examples.sh live   проходной прокси к живому API с ключом из QAIDA_API_KEY (без права на пакеты): пауза между
#                                запросами не меньше 2,2 с (не больше 0,5 запроса в секунду), не больше 100 запросов за
#                                запуск; ответ 429 — ждем Retry-After и повторяем один раз, повторный 429 — сбой. Запросы
#                                тратят суточный лимит ключа. Только по расписанию и вручную.
# Все примеры и рецепты ходят по адресу из QAIDA_API_URL; здесь он указывает на заглушку или прокси.
set -u
mode="${1:-stub}"
case "$mode" in stub|live) ;; *) echo "Режим: stub или live" >&2; exit 2 ;; esac
root="$(cd "$(dirname "$0")/.." && pwd)"
port="${STUB_PORT:-8766}"
work="$(mktemp -d)"
pids=()
failed=0
cleanup() { for pid in "${pids[@]:-}"; do [ -n "$pid" ] && kill "$pid" 2>/dev/null; done; rm -rf "$work"; }
trap cleanup EXIT
limiter=$(command -v timeout || command -v gtimeout || true)
if [ "$mode" = live ]; then
  key="${QAIDA_API_KEY:-}"
  [ -n "$key" ] || { echo "Режиму live нужен ключ в QAIDA_API_KEY" >&2; exit 2; }
else
  key="stub-key-for-local-checks"
fi
unset QAIDA_API_KEY      # примеры получают ключ явно: заодно проверяем их запуск без ключа

fail() { echo "::error::$*"; failed=1; }

start_api() {   # start_api ПОРТ [параметры tools/stub_api.py]
  local listen="$1"; shift
  python3 "$root/tools/stub_api.py" --port "$listen" "$@" 2>>"$work/api.log" &
  pids+=("$!")
  for _ in $(seq 1 50); do curl -fsS "http://127.0.0.1:$listen/_stub/summary" >/dev/null 2>&1 && return 0; sleep 0.1; done
  fail "заглушка на порту $listen не поднялась"; cat "$work/api.log"; exit 1
}

# Успех: код 0, непустой вывод, нет ответа-ошибки {"detail": ...} (curl без -f код 0 при ошибке API не вернет).
run_ok() {      # run_ok ПОДПИСЬ КОМАНДА...
  local label="$1"; shift
  local output code
  echo "::group::$label"
  output=$(${limiter:+$limiter 180} "$@" 2>&1); code=$?
  echo "$output" | cut -c1-200
  echo "::endgroup::"
  if [ "$code" -ne 0 ]; then fail "$label: код выхода $code"
  elif [ -z "$output" ] || echo "$output" | grep -q '^{"detail"'; then fail "$label: пустой вывод или ошибка API"; fi
}

# Без ключа скрипт печатает подсказку и выходит с кодом 1, ничего не вызывая.
run_needs_key() {
  local label="$1"; shift
  local output code
  output=$("$@" 2>&1); code=$?
  if [ "$code" -ne 1 ] || ! echo "$output" | grep -q 'QAIDA_API_KEY'; then fail "$label (без ключа): ожидалась подсказка про QAIDA_API_KEY и код 1, получен код $code"; fi
}

run_language() {   # run_language ЯЗЫК РАСШИРЕНИЕ ЗАПУСК...
  local language="$1" extension="$2"; shift 2
  if ! command -v "$1" >/dev/null 2>&1; then
    if [ -n "${GITHUB_ACTIONS:-}" ]; then fail "$language: нет $1"; else echo "::notice::$language: нет $1, пропускаю"; fi
    return
  fi
  cd "$root/examples/$language" || return
  local file
  for file in *."$extension"; do
    case "$file" in _*|qaida.*) continue ;; esac
    run_needs_key "$language/$file" "$@" "$file"
    case "$mode/$file" in live/batch.*) continue ;; esac      # пакетам нужно отдельное право
    QAIDA_API_KEY="$key" run_ok "$language/$file" "$@" "$file"
  done
}

rows_with_address() {   # сколько строк выходного CSV с заполненным full_path_rus
  python3 - "$1" <<'PY'
import csv, sys
print(sum(1 for row in csv.DictReader(open(sys.argv[1], encoding='utf-8-sig')) if row['full_path_rus']))
PY
}

check_csv() {   # check_csv ПОДПИСЬ ФАЙЛ
  local found
  found=$(rows_with_address "$2")
  [ "$found" = 5 ] && [ "$(wc -l < "$2")" -eq 6 ] || fail "$1: ожидалось 5 разобранных строк из 5, найдено $found"
}

run_recipes() {
  cd "$root/recipes" || return
  echo "::group::recipes/csv-clean"
  run_needs_key "csv-clean" python3 csv-clean/clean.py csv-clean/input.csv "$work/no-key.csv"
  QAIDA_API_KEY="$key" run_ok "csv-clean" python3 csv-clean/clean.py csv-clean/input.csv "$work/clean.csv"
  check_csv "csv-clean" "$work/clean.csv"
  if [ "$mode" = stub ]; then
    # Ключ без права на пакеты (403) и одно 429 с Retry-After: откат на /parse и повтор.
    start_api $((port + 1)) --forbid-batch --throttle-first 1
    QAIDA_API_URL="http://127.0.0.1:$((port + 1))" QAIDA_API_KEY="$key" run_ok "csv-clean (откат на /parse, повтор после 429)" python3 csv-clean/clean.py csv-clean/input.csv "$work/single.csv"
    check_csv "csv-clean без права на пакеты" "$work/single.csv"
  fi
  echo "::endgroup::"

  echo "::group::recipes/autocomplete-form"
  local form_port=$((port + 2)) form_pid
  run_needs_key "форма" node autocomplete-form/server.mjs
  PORT="$form_port" QAIDA_API_KEY="$key" node autocomplete-form/server.mjs >>"$work/form.log" 2>&1 &
  form_pid=$!
  for _ in $(seq 1 50); do curl -fsS "http://127.0.0.1:$form_port/" -o "$work/page.html" 2>/dev/null && break; sleep 0.1; done
  curl -fsS -G "http://127.0.0.1:$form_port/suggest" --data-urlencode 'q=достык 8' -o "$work/suggest.json" || fail "форма: /suggest не ответил"
  curl -fsS -G "http://127.0.0.1:$form_port/parse" --data-urlencode 'q=астана достык 8' -o "$work/parse.json" || fail "форма: /parse не ответил"
  grep -q '"suggestions"' "$work/suggest.json" && grep -q '"results"' "$work/parse.json" || fail "форма: в ответах нет suggestions или results"
  if grep -qF "$key" "$work/page.html" "$work/suggest.json" "$work/parse.json"; then fail "форма: ключ попал в ответы сервера"; fi
  kill "$form_pid" 2>/dev/null
  echo "::endgroup::"
}

if [ "$mode" = stub ]; then
  start_api "$port"
else
  start_api "$port" --proxy https://api.qaida.io --interval 2.2 --max-requests 100
fi
export QAIDA_API_URL="http://127.0.0.1:$port"

run_language curl sh bash
run_language python py python3
run_language javascript mjs node
run_language php php php
run_recipes

# Итог по запросам. Заглушка: любая 4xx и 5xx на основном порту — сбой примера. Живой API: любой сбой прокси.
summary=$(curl -fsS "http://127.0.0.1:$port/_stub/summary" | python3 -c 'import json, sys
print(json.dumps({k: v for k, v in json.load(sys.stdin).items() if k not in ("keys", "caught")}, ensure_ascii=False))')      # ключ в журнал не пишем
echo "Запросы: $summary"
read -r requests failures answered_429 < <(python3 - "$mode" "$summary" <<'PY'
import json, sys
mode, summary = sys.argv[1], json.loads(sys.argv[2])
print(summary['upstream'] if mode == 'live' else summary['requests'], len(summary['failures']), summary['status'].get('429', 0))
PY
)
[ "$failures" -eq 0 ] || fail "запросов со сбоем: $failures"
if [ "$mode" = live ]; then
  echo "Запросов к живому API: $requests; ответов 429: $answered_429"
  [ "$answered_429" -eq 0 ] || echo "::warning::живой API ответил 429: $answered_429 (первый 429 ждет Retry-After и повторяется, повторный — сбой)"
fi
exit "$failed"
