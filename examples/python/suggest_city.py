"""Подсказки внутри города: GET /suggest/city.

Город передается отдельным полем scope (название, код КАТО или UID), в строку q его не клеим. scope обязателен.
"""
from qaida import call

answer = call('/suggest/city', {'q': 'туран 4', 'scope': 'астана', 'limit': 3})
print('scope:', answer['scope']['name_ru'], '| КАТО:', answer['scope']['kato'])
for item in answer['suggestions']:
    print(item['kind'], '—', item['text_ru'])
