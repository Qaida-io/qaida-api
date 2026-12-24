"""Пакетный разбор до 100 адресов: POST /parse/batch (нужен ключ с правом на пакетную обработку)."""
from qaida import call

answer = call('/parse/batch', body={'addresses': ['достык 89б', 'астана кабанбай батыра 11/5'], 'scope': 'алматы'})
for item in answer['items']:
    best = item['results'][0] if item['results'] else None
    print(item['address'], '→', best['full_path_rus'] if best else 'не найден', '| scope_conflict:', item['scope_conflict'])
