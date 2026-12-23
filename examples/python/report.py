"""Паспорт объекта недвижимости по РКА или адресу: GET /report (без ключа — /demo/report)."""
from qaida import call

# Адрес дома; чтобы получить квартиру, добавьте ее номер: «..., кв. 45».
answer = call('/report', {'q': 'астана проспект туран 46а'})
match = answer.get('match') or {}                   # у запроса по РКА блока match нет
confirmed = not match or (match['level'] == 'house' and match['type'] not in ('partial', 'ambiguous') and not match['ambiguous'])
print(answer['object']['address_ru'], '' if confirmed else '(проверьте адрес: совпадение неточное)')
print('объект:', answer['object_status'], '| год постройки:', answer['building']['year_built'], '| этажей:', answer['building']['floors'])

# building_only — найдено только здание: записи его квартир не считаются, число сделок равно 0.
if answer['object_status'] == 'found':
    deals = answer['deals']
    print('сделок:', deals['count'], '| первая:', deals['first_date'], '| последняя:', deals['last_date'])

# Поле по дополнительному доступу приходит строкой '*****'; null — сделок для медианы мало.
for title, level in (('дом', 'building'), ('район', 'kato'), ('регион', 'region')):
    price = answer['prices'][level]
    if price == '*****':
        print(f'медиана цены за м², {title}: по дополнительному доступу')
    elif price is None or price['median_m2'] is None:
        print(f'медиана цены за м², {title}: нет данных')
    else:
        print(f'медиана цены за м², {title}:', price['median_m2'], '| сделок:', price['n'])
