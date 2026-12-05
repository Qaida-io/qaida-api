"""Разбор адреса с поиском по стране: GET /parse/extended (без ключа — /demo/parse/extended)."""
from qaida import call

# Города в строке нет: улицу «Достык» ищем по всей стране, кандидатов несколько.
answer = call('/parse/extended', {'q': 'достык 8', 'top_k': 3})
for result in answer['results']:
    lon, lat = result['point']                      # порядок [lon, lat], как в GeoJSON
    print(result['full_path_rus'], f'({lat}, {lon})')

# Блок search есть в каждом ответе /extended: как прочитана строка.
search = answer['search']
print('search:', search['mode'], '| гипотеза:', search.get('hypothesis'), '| полнота:', search.get('complete'),
      '| отброшено слов:', search.get('dropped'))
