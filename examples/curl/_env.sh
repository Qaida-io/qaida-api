# Общие настройки примеров curl: подключается командой `. ./_env.sh`.
# Ключ API берется из QAIDA_API_KEY и уходит в заголовке X-Api-Key; без ключа пример печатает подсказку и ничего не вызывает.
BASE="${QAIDA_API_URL:-https://api.qaida.io}"
if [ -z "$QAIDA_API_KEY" ]; then echo "Задайте QAIDA_API_KEY: бесплатный ключ выдается в кабинете https://qaida.io" >&2; exit 1; fi
AUTH=(-H "X-Api-Key: $QAIDA_API_KEY")
