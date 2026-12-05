"""Подсказки по частичному вводу: GET /suggest."""
from qaida import call

answer = call('/suggest', {'q': 'алматы абылай х', 'limit': 3})
for item in answer['suggestions']:
    print(item['kind'], '—', item['text_ru'])
