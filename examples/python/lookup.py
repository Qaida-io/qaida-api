"""Адрес по коду реестра (новый индекс, РКА, старый индекс): GET /lookup."""
from qaida import call

answer = call('/lookup', {'q': 'Z05T9X8'})
print('найдено по:', answer['matched_by'], '| зданий:', answer['house_count'])
print(answer['results'][0]['full_path_rus'])
