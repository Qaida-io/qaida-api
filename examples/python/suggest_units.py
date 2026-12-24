"""Подсказки квартир: GET /suggest с units=true.

Когда в вводе есть «кв» и дом найден, в списке подсказок появляются kind = "apartment". По умолчанию units=false.
"""
from qaida import call

answer = call('/suggest', {'q': 'астана проспект туран 46а кв 1', 'units': 'true', 'limit': 5})
for item in answer['suggestions']:
    print(item['kind'], '—', item['text_ru'])
