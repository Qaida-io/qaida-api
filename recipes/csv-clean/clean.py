#!/usr/bin/env python3
"""Чистка CSV с адресами через Qaida API: на выходе стандартный адрес, КАТО, РКА, индекс и координата.

    python3 clean.py input.csv output.csv [--column address] [--scope алматы]

Только стандартная библиотека (Python 3.8+).

QAIDA_API_KEY не задан — разбор идет в открытое демо /demo/parse, берутся первые 5 строк (лимит демо — 120 запросов
в час с одного IP). Задан — в боевые ручки: пачками по 100 адресов через /parse/batch, а если у ключа нет права на
пакетную обработку (403) — по одному через /parse. Ответы 429 и 503 повторяются после паузы Retry-After.
"""
import argparse
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = os.environ.get('QAIDA_API_URL', 'https://api.qaida.io')
KEY = os.environ.get('QAIDA_API_KEY')

DEMO_ROWS = 5        # сколько строк берем без ключа
BATCH_SIZE = 100     # максимум адресов в одном /parse/batch
PAUSE = 0.5          # пауза между одиночными запросами: лимит ключа на /parse — 2 запроса в секунду
MAX_WAIT = 60        # дольше этого Retry-After не ждем: лимит исчерпан, повторите позже
MAX_LENGTH = 200     # длина адреса, которую принимает API

COLUMNS = ['full_path_rus', 'kato', 'rca', 'postcode', 'lat', 'lon', 'match_level', 'match_type']


class BatchForbidden(Exception):
    """У ключа нет права на пакетную обработку."""


def request(path, params=None, body=None, retries=5):
    """GET (или POST с телом body) на ручку path; без ключа ходит в /demo<path>. Повторяет только 429 и 503."""
    url = BASE + ('' if KEY else '/demo') + path
    if params:
        url += '?' + urllib.parse.urlencode(params)
    headers = {'X-Api-Key': KEY} if KEY else {}
    data = None
    if body is not None:
        data = json.dumps(body).encode('utf-8')
        headers['Content-Type'] = 'application/json'
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 403 and path == '/parse/batch':
                raise BatchForbidden() from None
            if error.code in (429, 503) and attempt < retries:
                wait = int(error.headers.get('Retry-After', 1))
                if wait > MAX_WAIT:
                    sys.exit(f'Лимит запросов исчерпан, повторите через {wait} с')
                print(f'  {error.code}: пауза {wait} с', file=sys.stderr)
                time.sleep(wait)
                continue
            sys.exit(f'{error.code}: {error.read().decode("utf-8")}')


def parse_single(address, scope):
    """Один адрес через /parse. extended=false: как у /parse/batch, поиск по стране не включается."""
    params = {'q': address, 'top_k': 1, 'extended': 'false'}
    if scope:
        params['scope'] = scope
    results = request('/parse', params)['results']
    return results[0] if results else None


def parse_batch(addresses, scope):
    """Пачка до 100 адресов через /parse/batch; список лучших кандидатов в порядке запроса (None — не разобран)."""
    body = {'addresses': addresses, 'top_k': 1}
    if scope:
        body['scope'] = scope
    items = request('/parse/batch', body=body)['items']
    return [item['results'][0] if item['results'] else None for item in items]


def flatten(result):
    """Кандидат ответа → значения столбцов COLUMNS."""
    if result is None:
        return dict.fromkeys(COLUMNS, '')
    nodes = result.get('hierarchy', [])
    kato = next((node['cato'] for node in reversed(nodes) if node['type'] == 'ats' and node.get('cato')), '')
    building = next((node for node in nodes if node['type'] == 'building'), {})
    lon, lat = result['point']                      # порядок [lon, lat], как в GeoJSON
    match = result.get('match') or {}               # в демо блока match нет
    return {
        'full_path_rus': result.get('full_path_rus', ''),
        'kato': kato,
        'rca': building.get('rca', ''),
        'postcode': building.get('postcode') or '',
        'lat': '' if lat is None else lat,
        'lon': '' if lon is None else lon,
        'match_level': match.get('level', ''),
        'match_type': match.get('type', ''),
    }


def main():
    arguments = argparse.ArgumentParser(description='Чистка CSV с адресами через Qaida API')
    arguments.add_argument('input', help='входной CSV (UTF-8) со столбцом адресов')
    arguments.add_argument('output', help='выходной CSV: все столбцы входа и столбцы ' + ', '.join(COLUMNS))
    arguments.add_argument('--column', default='address', help='название столбца с адресом (по умолчанию address)')
    arguments.add_argument('--scope', help='город или область для всех строк: название, код КАТО или UID')
    options = arguments.parse_args()

    with open(options.input, encoding='utf-8-sig', newline='') as source:
        reader = csv.DictReader(source)
        if options.column not in (reader.fieldnames or []):
            sys.exit(f'В {options.input} нет столбца «{options.column}»: есть {reader.fieldnames}')
        fieldnames = reader.fieldnames + [name for name in COLUMNS if name not in reader.fieldnames]
        rows = list(reader)

    if not KEY and len(rows) > DEMO_ROWS:
        print(f'QAIDA_API_KEY не задан: демо, берем первые {DEMO_ROWS} строк из {len(rows)}', file=sys.stderr)
        rows = rows[:DEMO_ROWS]

    # Пустые и слишком длинные адреса API не принимает: строка остается с пустыми столбцами.
    todo = [index for index, row in enumerate(rows) if 1 <= len((row[options.column] or '').strip()) <= MAX_LENGTH]
    addresses = [rows[index][options.column].strip() for index in todo]
    if len(todo) < len(rows):
        print(f'Пропущено пустых или длиннее {MAX_LENGTH} знаков: {len(rows) - len(todo)}', file=sys.stderr)

    results = []
    use_batch = bool(KEY)
    while len(results) < len(addresses):
        start = len(results)
        if use_batch:
            try:
                results += parse_batch(addresses[start:start + BATCH_SIZE], options.scope)
            except BatchForbidden:
                print('У ключа нет права на пакетную обработку: разбираем по одному через /parse', file=sys.stderr)
                use_batch = False
                continue
        else:
            results.append(parse_single(addresses[start], options.scope))
            time.sleep(PAUSE)
        print(f'Разобрано {len(results)} из {len(addresses)}', file=sys.stderr)

    for row in rows:
        row.update(dict.fromkeys(COLUMNS, ''))
    for index, result in zip(todo, results):
        rows[index].update(flatten(result))

    with open(options.output, 'w', encoding='utf-8-sig', newline='') as target:   # BOM: Excel открывает кириллицу
        writer = csv.DictWriter(target, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    found = sum(1 for result in results if result is not None)
    confirmed = sum(1 for row in rows if row['match_level'] == 'house' and row['match_type'] != 'partial')
    print(f'Готово: {options.output}. Найдено {found} из {len(rows)}', end='')
    print(f', подтверждено до здания {confirmed}.' if KEY else ' (в демо подтверждение до здания не отдается).')


if __name__ == '__main__':
    main()
