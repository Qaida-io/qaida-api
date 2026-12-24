"""Подсказки с короткой подписью: GET /suggest/compact.

Те же подсказки, что у /suggest, но text_ru и text_kz без «Республика Казахстан» и с короткими типами.
"""
from qaida import call

answer = call('/suggest/compact', {'q': 'алматы абылай х', 'limit': 3})
for item in answer['suggestions']:
    print(item['kind'], '—', item['text_ru'])
