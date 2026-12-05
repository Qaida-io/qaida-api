"""Разбор с дополнительными данными: GET /parse с include=prices,building_info,apartment (нужен ключ).

prices — цены за м², building_info — год постройки и этажность, apartment — узел квартиры в hierarchy.
Поля по дополнительному доступу (п. 3.6 Условий) без него приходят строкой "*****".
"""
import sys

from qaida import KEY, call

if not KEY:
    sys.exit('Задайте QAIDA_API_KEY: у параметра include нет демо-варианта')
answer = call('/parse', {'q': 'астана проспект туран 46а кв 12', 'include': 'prices,building_info,apartment', 'top_k': 1})
for result in answer['results']:
    print(result['full_path_rus'])
    print('цены за м²:', result.get('market'))
    for node in result['hierarchy']:
        if node['type'] == 'building':
            print('год:', node.get('year_built'), '| этажей:', node.get('floors'), '| квартир:', node.get('flats_count'))
        elif node['type'] == 'apartment':
            print('помещение:', node['type_ru'], node['number'], '| РКА:', node.get('rca'))
