#!/usr/bin/env bash
# Запускает примеры одного языка, которые работают без ключа: curl, python, javascript или php.
#   tools/run_demo_examples.sh python
# Ответ 429 демо (лимит по IP, общий у раннеров) и превышение времени дают предупреждение, любая другая ошибка — сбой.
set -u
language="${1:?Укажите язык: curl, python, javascript или php}"
case "$language" in
  curl) extension=sh; runner=(bash) ;;
  python) extension=py; runner=(python3) ;;
  javascript) extension=mjs; runner=(node) ;;
  php) extension=php; runner=(php) ;;
  *) echo "Неизвестный язык: $language" >&2; exit 2 ;;
esac
limiter=$(command -v timeout || command -v gtimeout || true)
unset QAIDA_API_KEY QAIDA_API_URL
cd "$(dirname "$0")/../examples/$language" || exit 2

failed=0
for file in *."$extension"; do
  case "$file" in _*|qaida.*) continue ;; esac
  grep -q 'Задайте QAIDA_API_KEY' "$file" && continue        # скрипту нужен ключ
  echo "::group::$language/$file"
  output=$(${limiter:+$limiter 90} "${runner[@]}" "$file" 2>&1)
  code=$?
  echo "$output" | cut -c1-300
  echo "::endgroup::"
  if [ "$code" -eq 124 ]; then
    echo "::warning::$language/$file: превышено время, возможно лимит демо"
  elif [ "$code" -ne 0 ]; then
    echo "::error::$language/$file: код выхода $code"; failed=1
  elif echo "$output" | grep -q 'Rate limit exceeded'; then
    echo "::warning::$language/$file: лимит демо исчерпан, проверка пропущена"
  elif [ -z "$output" ] || echo "$output" | grep -q '^{"detail"'; then
    echo "::error::$language/$file: пустой ответ или ошибка API"; failed=1
  fi
done
exit "$failed"
