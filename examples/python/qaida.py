"""Минимальный клиент Qaida API на стандартной библиотеке (Python 3.8+).

Ключ API берется из QAIDA_API_KEY и уходит в заголовке X-Api-Key; без ключа пример печатает подсказку и ничего не вызывает.
Ключ держите на сервере, не в коде страницы.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = os.environ.get('QAIDA_API_URL', 'https://api.qaida.io')
KEY = os.environ.get('QAIDA_API_KEY')
if not KEY:
    sys.exit('Задайте QAIDA_API_KEY: бесплатный ключ выдается в кабинете https://qaida.io')


def call(path, params=None, body=None, retries=3):
    """GET (или POST с телом body) на ручку path.

    Таймаут 5 секунд. Повторяет только 429 и 503, выждав Retry-After: остальные коды при повторе вернутся теми же.
    """
    url = BASE + path
    if params:
        url += '?' + urllib.parse.urlencode(params)      # кириллица кодируется здесь
    headers = {'X-Api-Key': KEY}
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

    Блок match убран параметром exclude=match — вернется None.
    """
    match = result.get('match')
    if match is None:
        return None
    return match['level'] == 'house' and match['type'] != 'partial'
