"""Подсказки с поиском по стране: GET /suggest/extended (без ключа — /demo/suggest/extended)."""
from qaida import call

# Города в строке нет: улицы и дома берутся по всей стране.
answer = call('/suggest/extended', {'q': 'достык 8', 'limit': 3})
for item in answer['suggestions']:
    print(item['kind'], '—', item['text_ru'])

# Блок search есть в каждом ответе /extended.
print('search:', answer['search']['mode'], '| гипотеза:', answer['search'].get('hypothesis'))
