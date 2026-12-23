#!/usr/bin/env python3
"""Кладет в коллекцию Postman сохраненные ответы из примеров описания OpenAPI.

Примеры берутся из openapi/qaida-public-v1.json (поле example у ответа 200): единый источник, отдельных копий нет.
Запрос в коллекции получает те же параметры, что у примера, чтобы запрос и сохраненный ответ совпадали. Исключение — паспорт
объекта (/report): адрес в примере вымышленный, живой API ответит на него 404, поэтому параметры примера получает только
сохраненный ответ, а сам запрос остается с настоящим адресом дома.

    python3 tools/build_postman.py           # записать коллекцию
    python3 tools/build_postman.py --check   # проверить, что файл уже равен сборке (для CI)

Только стандартная библиотека.
"""
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / 'openapi' / 'qaida-public-v1.json'
COLLECTION = ROOT / 'postman' / 'qaida-api.postman_collection.json'

NAME_KEYED = '200: пример (поля дополнительного доступа закрыты «*****»)'
NAME_DEMO = '200: пример демо (как отдает живое демо)'
NAME_REPORT = '200: пример, данные вымышленные (поля дополнительного доступа закрыты «*****»)'
REPORT_PATHS = ('/report', '/demo/report')


def items(nodes):
    """Все запросы коллекции, папки раскрываются."""
    for node in nodes:
        if 'item' in node:
            yield from items(node['item'])
        else:
            yield node


def set_query(request, example):
    """Выровнять параметры запроса по примеру: q — из query, lat и lon — из query-словаря."""
    query = example.get('query')
    values = {'q': query} if isinstance(query, str) else {k: v for k, v in (query or {}).items()}
    url = request['url']
    for param in url['query']:
        if param['key'] in values:
            param['value'] = str(values[param['key']])
    url['raw'] = url['host'][0] + '/' + '/'.join(url['path']) + '?' + '&'.join(f"{p['key']}={p['value']}" for p in url['query'])


def build():
    spec = json.loads(SPEC.read_text(encoding='utf8'))
    collection = json.loads(COLLECTION.read_text(encoding='utf8'))
    for item in items(collection['item']):
        method, path = item['name'].split(' ', 1)
        content = spec['paths'][path][method.lower()]['responses']['200']['content']['application/json']
        example = content.get('example')
        if example is None and 'examples' in content:      # у /report примеров два, первый — без дополнительного доступа
            example = next(iter(content['examples'].values()))['value']
        if example is None:
            item['response'] = []
            continue
        original = copy.deepcopy(item['request'])
        set_query(original, example)
        if path not in REPORT_PATHS:
            item['request'] = copy.deepcopy(original)
        original.pop('description', None)
        item['response'] = [{
            'name': NAME_REPORT if path in REPORT_PATHS else NAME_DEMO if path.startswith('/demo/') else NAME_KEYED,
            'originalRequest': original,
            'status': 'OK',
            'code': 200,
            '_postman_previewlanguage': 'json',
            'header': [{'key': 'Content-Type', 'value': 'application/json'}],
            'cookie': [],
            'body': json.dumps(example, ensure_ascii=False, indent=2),
        }]
    return json.dumps(collection, ensure_ascii=False, indent=2) + '\n'


def main():
    text = build()
    if '--check' in sys.argv:
        if COLLECTION.read_text(encoding='utf8') != text:
            sys.exit('postman/qaida-api.postman_collection.json расходится с описанием: запустите tools/build_postman.py')
        print('Коллекция Postman равна сборке из описания')
    else:
        COLLECTION.write_text(text, encoding='utf8')
        print('Записано:', COLLECTION.relative_to(ROOT))


if __name__ == '__main__':
    main()
