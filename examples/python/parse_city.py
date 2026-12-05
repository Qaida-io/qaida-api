"""Разбор адреса внутри города: GET /parse/city (нужен ключ).

Город передается отдельным полем scope (название, код КАТО или UID), в строку q его не клеим. scope обязателен.
"""
import sys

from qaida import KEY, call

if not KEY:
    sys.exit('Задайте QAIDA_API_KEY: у /parse/city нет демо-варианта')
answer = call('/parse/city', {'q': 'проспект туран 46а', 'scope': 'астана', 'top_k': 1})
scope = answer['scope']                              # как сервис понял scope
print('scope:', scope['name_ru'], '| КАТО:', scope['kato'], '| распознан по:', scope['matched_by'])
for result in answer['results']:
    lon, lat = result['point']
    print(result['full_path_rus'], f'({lat}, {lon})')
