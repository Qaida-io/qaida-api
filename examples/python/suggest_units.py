"""Подсказки квартир: GET /suggest с units=true (нужен ключ).

Когда в вводе есть «кв» и дом найден, в списке подсказок появляются kind = "apartment". По умолчанию units=false.
"""
import sys

from qaida import KEY, call

if not KEY:
    sys.exit('Задайте QAIDA_API_KEY: у параметра units нет демо-варианта')
answer = call('/suggest', {'q': 'астана проспект туран 46а кв 1', 'units': 'true', 'limit': 5})
for item in answer['suggestions']:
    print(item['kind'], '—', item['text_ru'])
