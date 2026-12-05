"""Подсказки с короткой подписью: GET /suggest/compact (нужен ключ).

Те же подсказки, что у /suggest, но text_ru и text_kz без «Республика Казахстан» и с короткими типами.
"""
import sys

from qaida import KEY, call

if not KEY:
    sys.exit('Задайте QAIDA_API_KEY: у /suggest/compact нет демо-варианта')
answer = call('/suggest/compact', {'q': 'алматы абылай х', 'limit': 3})
for item in answer['suggestions']:
    print(item['kind'], '—', item['text_ru'])
