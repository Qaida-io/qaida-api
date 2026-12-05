# Общие настройки примеров curl: подключается командой `. ./_env.sh`.
# QAIDA_API_KEY не задан — примеры ходят в открытое демо (/demo/*, без ключа, с лимитом по IP);
# задан — в боевые ручки с заголовком X-Api-Key.
BASE="${QAIDA_API_URL:-https://api.qaida.io}"
if [ -n "$QAIDA_API_KEY" ]; then
  PREFIX=""
  AUTH=(-H "X-Api-Key: $QAIDA_API_KEY")
else
  PREFIX="/demo"
  AUTH=()
fi
