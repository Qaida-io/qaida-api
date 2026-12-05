"""Разбор адреса: GET /parse."""
from qaida import call, confirmed

answer = call('/parse', {'q': 'астана кабанбай батыра 11/5', 'top_k': 1})
for result in answer['results']:
    lon, lat = result['point']                      # порядок [lon, lat], как в GeoJSON
    print(result['full_path_rus'], f'({lat}, {lon})', 'подтвержден:', confirmed(result))
    building = next(n for n in result['hierarchy'] if n['type'] == 'building')
    print('индекс:', building['postcode'], '| РКА:', building.get('rca'))

# Город известен заранее — передайте его в scope.
answer = call('/parse', {'q': 'достык 89б', 'scope': 'алматы', 'top_k': 1})
print(answer['results'][0]['full_path_rus'], '| scope:', answer['scope'], '| scope_conflict:', answer['scope_conflict'])
