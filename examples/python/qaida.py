"""Минимальный клиент Qaida API на стандартной библиотеке (Python 3.8+).

QAIDA_API_KEY не задан — вызовы идут в открытое демо /demo/* (без ключа, лимит по IP, сокращенный ответ);
задан — в боевые ручки с заголовком X-Api-Key. Ключ держите на сервере, не в коде страницы.
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = os.environ.get('QAIDA_API_URL', 'https://api.qaida.io')
KEY = os.environ.get('QAIDA_API_KEY')


def call(path, params=None, body=None, retries=3):
    """GET (или POST с телом body) на ручку path; без ключа ходит в /demo<path>.

    Таймаут 5 секунд. Повторяет только 429 и 503, выждав Retry-After: остальные коды при повторе вернутся теми же.
    """
    url = BASE + ('' if KEY else '/demo') + path
    if params:
        url += '?' + urllib.parse.urlencode(params)      # кириллица кодируется здесь
    headers = {'X-Api-Key': KEY} if KEY else {}
    data = None
    if body is not None:
        data = json.dumps(body).encode('utf-8')
        headers['Content-Type'] = 'application/json'
    for attempt in range(retries):
        request = urllib.request.Request(url, data=data, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code in (429, 503) and attempt + 1 < retries:
                time.sleep(int(error.headers.get('Retry-After', 1)))
                continue
            raise RuntimeError(f'{error.code}: {error.read().decode("utf-8")}') from None


def confirmed(result):
    """Адрес подтвержден до здания: match.level == "house" и match.type != "partial".

    В демо блока match нет — там вернется None.
    """
    match = result.get('match')
    if match is None:
        return None
    return match['level'] == 'house' and match['type'] != 'partial'
