"""Подсказки внутри города: GET /suggest/city (нужен ключ).

Город передается отдельным полем scope (название, код КАТО или UID), в строку q его не клеим. scope обязателен.
"""
import sys

from qaida import KEY, call

if not KEY:
    sys.exit('Задайте QAIDA_API_KEY: у /suggest/city нет демо-варианта')
answer = call('/suggest/city', {'q': 'туран 4', 'scope': 'астана', 'limit': 3})
print('scope:', answer['scope']['name_ru'], '| КАТО:', answer['scope']['kato'])
for item in answer['suggestions']:
    print(item['kind'], '—', item['text_ru'])
