"""Подсказки по стране с короткой подписью: GET /suggest/compact/extended (нужен ключ).

То же, что /suggest/extended, но text_ru и text_kz короткие, как у /suggest/compact.
"""
import sys

from qaida import KEY, call

if not KEY:
    sys.exit('Задайте QAIDA_API_KEY: у /suggest/compact/extended нет демо-варианта')
answer = call('/suggest/compact/extended', {'q': 'достык 8', 'limit': 3})
for item in answer['suggestions']:
    print(item['kind'], '—', item['text_ru'])
print('search:', answer['search']['mode'], '| гипотеза:', answer['search'].get('hypothesis'))
