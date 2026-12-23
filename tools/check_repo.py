#!/usr/bin/env python3
"""Проверка репозитория: описание, коллекция Postman, примеры и рецепты не расходятся.

    python3 tools/check_repo.py

Нужен PyYAML (pip install pyyaml). Проверяет:
  1. YAML-описание равно JSON-описанию.
  2. Коллекция Postman обращается только к путям и параметрам описания и равна сборке tools/build_postman.py.
  3. Каждый пример (curl, Python, JavaScript, PHP) и рецепты используют только пути и параметры описания;
     у каждого языка один и тот же набор скриптов.
  4. В файлах нет ключей API (48 шестнадцатеричных знаков) и буквы «е с точками» (в текстах проекта всегда «е»).
  5. В сохраненных ответах Postman закрыты маской поля дополнительного доступа; лицензия и три README согласованы.
Выходной код 1, если нашлась хоть одна проблема.
"""
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SPEC_JSON = ROOT / 'openapi' / 'qaida-public-v1.json'
SPEC_YAML = ROOT / 'openapi' / 'qaida-public-v1.yaml'
COLLECTION = ROOT / 'postman' / 'qaida-api.postman_collection.json'
TEXT_SUFFIXES = {'.md', '.json', '.yaml', '.yml', '.py', '.mjs', '.php', '.sh', '.html', '.csv', '.txt'}
LANGUAGES = {'curl': '.sh', 'python': '.py', 'javascript': '.mjs', 'php': '.php'}
OPTIONS_KEYS = {'params', 'body', 'retries'}      # ключи настроек вызова в JavaScript-клиенте, а не параметры API

MASK = '*****'
EXTRA_FIELDS = ('cadastre_number', 'land_cadastre_number', 'floors', 'flats_count', 'non_residential_count', 'market')
DEMO_MASKED = ('rca', 'cadastre_number', 'land_cadastre_number')   # живое демо цены и атрибуты дома отдает открытыми
# Паспорт объекта: этажность и число квартир здесь открыты, закрыты другие поля (описание /report, «Два уровня ответа»).
REPORT_MASKED = ('object.rca', 'object.cadastre_number', 'object.area', 'codes.cadastre_number', 'codes.land_cadastre_number',
                 'deals.items', 'events.by_document', 'events.items', 'market', 'prices.building', 'prices.street', 'estimate')
README_FILES = {'en': 'README.en.md', 'ru': 'README.md', 'kk': 'README.kk.md'}
CLONE = 'git clone https://github.com/qaida-io/qaida-api && cd qaida-api/examples'

problems = []


def problem(message):
    problems.append(message)


def rel(path):
    return path.relative_to(ROOT)


def spec_operations(spec):
    """{(METHOD, path): набор допустимых имен параметров (запрос и тело)}."""
    result = {}
    for path, methods in spec['paths'].items():
        for method, operation in methods.items():
            names = set()
            for parameter in operation.get('parameters', []):
                if '$ref' in parameter:
                    parameter = spec['components']['parameters'][parameter['$ref'].split('/')[-1]]
                names.add(parameter['name'])
            body = operation.get('requestBody', {}).get('content', {}).get('application/json', {}).get('schema')
            if body:
                schema = spec['components']['schemas'][body['$ref'].split('/')[-1]] if '$ref' in body else body
                names |= set(schema.get('properties', {}))
            result[(method.upper(), path)] = names
    return result


def check_yaml_equals_json(spec):
    loaded = yaml.safe_load(SPEC_YAML.read_text(encoding='utf8'))
    if loaded != spec:
        problem('openapi/qaida-public-v1.yaml не равен qaida-public-v1.json')


def check_postman(operations):
    collection = json.loads(COLLECTION.read_text(encoding='utf8'))
    stack = list(collection['item'])
    while stack:
        item = stack.pop()
        if 'item' in item:
            stack.extend(item['item'])
            continue
        request = item['request']
        path = '/' + '/'.join(request['url']['path'])
        key = (request['method'], path)
        if key not in operations:
            problem(f'Postman: «{item["name"]}» — в описании нет {key[0]} {path}')
            continue
        used = {param['key'] for param in request['url'].get('query', [])}
        if request['method'] == 'POST':
            used |= set(json.loads(request['body']['raw']))
        for name in sorted(used - operations[key]):
            problem(f'Postman: «{item["name"]}» — у {path} нет параметра {name}')
    sys.path.insert(0, str(ROOT / 'tools'))
    import build_postman
    if COLLECTION.read_text(encoding='utf8') != build_postman.build():
        problem('Postman: коллекция расходится с описанием, запустите tools/build_postman.py')


def unmasked(node, keys, where='', apartment_rca=False):
    """Пути, где поле из keys (и РКА узла квартиры при apartment_rca) не закрыто маской."""
    found = []
    if isinstance(node, dict):
        for key, value in node.items():
            here = f'{where}.{key}'
            if key in keys and value != MASK:
                found.append(here)
            elif apartment_rca and key == 'rca' and node.get('type') == 'apartment' and value != MASK:
                found.append(here)
            else:
                found += unmasked(value, keys, here, apartment_rca)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            found += unmasked(value, keys, f'{where}[{index}]', apartment_rca)
    return found


def report_unmasked(answer, demo):
    """Поля паспорта, которые должны быть закрыты и не закрыты; в демо закрыта еще и РКА здания."""
    found = []
    for path in REPORT_MASKED + (('codes.rca_building',) if demo else ()):
        value = answer
        for key in path.split('.'):
            value = value[key]
        if value != MASK:
            found.append('.' + path)
    return found


def check_postman_masks():
    """В сохраненных ответах ручек с ключом поля доп. доступа закрыты; у демо закрыты РКА и кадастровые номера."""
    collection = json.loads(COLLECTION.read_text(encoding='utf8'))
    stack = list(collection['item'])
    while stack:
        item = stack.pop()
        if 'item' in item:
            stack.extend(item['item'])
            continue
        demo = item['name'].split(' ', 1)[1].startswith('/demo/')
        for response in item.get('response', []):
            keys, apartment = (DEMO_MASKED, False) if demo else (EXTRA_FIELDS, True)
            answer = json.loads(response['body'])
            report = item['name'].endswith('/report')
            for where in report_unmasked(answer, demo) if report else unmasked(answer, keys, apartment_rca=apartment):
                problem(f'Postman: «{item["name"]}», ответ «{response["name"]}» — поле не закрыто маской: {where}')
    auth = {entry['key']: entry['value'] for entry in collection['auth']['apikey']}
    if collection['auth']['type'] != 'apikey' or auth != {'key': 'X-Api-Key', 'value': '{{apiKey}}', 'in': 'header'}:
        problem('Postman: ключ должен идти заголовком X-Api-Key из переменной {{apiKey}}')


def check_license_and_readmes():
    licence = (ROOT / 'LICENSE').read_text(encoding='utf8')
    if not (licence.startswith('MIT License') and 'Copyright (c) 2026 ИП Tenzor (Qaida)' in licence):
        problem('LICENSE: ожидается MIT и держатель «ИП Tenzor (Qaida)»')
    spec = json.loads(SPEC_JSON.read_text(encoding='utf8'))
    if spec['info'].get('license') != {'name': 'MIT', 'identifier': 'MIT'}:
        problem('Описание: info.license должна быть MIT')
    for language, name in README_FILES.items():
        text = (ROOT / name).read_text(encoding='utf8')
        for other_language, other in README_FILES.items():
            if other_language != language and f'({other})' not in text:
                problem(f'{name}: нет ссылки на {other}')
        if CLONE not in text:
            problem(f'{name}: нет команды клонирования «{CLONE}»')
        for line in text.splitlines():
            if line.startswith(('| `GET', '| `POST')):          # таблица ручек: последний столбец — название скрипта
                match = re.fullmatch(r'`(\w+)`(?: \((?:ключ|key|кілт)\))?', line.strip().strip('|').split('|')[-1].strip())
                if match and not (ROOT / 'examples' / 'python' / f'{match.group(1)}.py').exists():
                    problem(f'{name}: в таблице ручек назван скрипт {match.group(1)}, которого нет в examples')


def balanced(text, start):
    """Текст внутри скобок, открытая скобка стоит на позиции start."""
    depth = 0
    quote = None
    for index in range(start, len(text)):
        char = text[index]
        if quote:
            if char == quote and text[index - 1] != '\\':
                quote = None
        elif char in '\'"':
            quote = char
        elif char == '(':
            depth += 1
        elif char == ')':
            depth -= 1
            if depth == 0:
                return text[start + 1:index]
    return text[start + 1:]


def calls(path, text):
    """[(путь ручки, использованные имена параметров, это POST)] из вызовов клиента в тексте примера."""
    found = []
    suffix = path.suffix
    if suffix == '.sh':
        for match in re.finditer(r'curl -sS[^\n]*?"\$BASE(?:\$PREFIX)?(/[^"?]+)"', text):
            block = text[match.start():]
            block = block[:block.find('\n\n')] if '\n\n' in block else block
            names = set(re.findall(r'--data-urlencode "(\w+)=', block))
            post = '-d \'{' in block
            if post:
                names |= set(re.findall(r'"(\w+)":', re.search(r"-d '(\{.*?\})'", block, re.S).group(1)))
            found.append((match.group(1), names, post))
        return found
    pattern = {'.py': r'\bcall\(\s*\'(/[^\']+)\'', '.mjs': r'\bcall\(\s*\'(/[^\']+)\'', '.php': r'\bqaida_call\(\s*\'(/[^\']+)\''}[suffix]
    for match in re.finditer(pattern, text):
        arguments = balanced(text, text.index('(', match.start()))
        if suffix == '.py':
            names = set(re.findall(r"'(\w+)'\s*:", arguments)) | set(re.findall(r'\bbody=', arguments) and ['__body__'])
        elif suffix == '.mjs':
            names = set(re.findall(r'\b(\w+)\s*:', re.sub(r"'[^']*'", "''", arguments))) - OPTIONS_KEYS
        else:
            names = set(re.findall(r"'(\w+)'\s*=>", arguments))
        post = '__body__' in names or (suffix == '.mjs' and re.search(r'\bbody\s*:', arguments) is not None) \
            or (suffix == '.php' and path.name == 'batch.php')
        names.discard('__body__')
        found.append((match.group(1), names, post))
    return found


def check_examples(operations):
    by_language = {}
    for language, suffix in LANGUAGES.items():
        files = sorted((ROOT / 'examples' / language).glob('*' + suffix))
        by_language[language] = {file.stem for file in files if not file.stem.startswith(('_', 'qaida'))}
        for file in files:
            if file.stem.startswith(('_', 'qaida')):
                continue
            text = file.read_text(encoding='utf8')
            only_with_key = 'QAIDA_API_KEY' in text and ('Задайте QAIDA_API_KEY' in text)
            uses_demo_prefix = '$PREFIX' in text or suffix != '.sh'
            made = calls(file, text)
            if not made:
                problem(f'{rel(file)}: не найден ни один вызов API')
            for api_path, names, post in made:
                targets = [api_path] if only_with_key or api_path.startswith('/demo') else [api_path]
                if uses_demo_prefix and not only_with_key and not api_path.startswith('/demo'):
                    targets.append('/demo' + api_path)       # без ключа тот же вызов идет в демо
                for target in targets:
                    key = ('POST' if post else 'GET', target)
                    if key not in operations:
                        if target.startswith('/demo/') and key[1] == '/demo' + api_path:
                            problem(f'{rel(file)}: у демо нет ручки {key[1]}, но скрипт работает и без ключа')
                        else:
                            problem(f'{rel(file)}: в описании нет {key[0]} {target}')
                        continue
                    for name in sorted(names - operations[key]):
                        problem(f'{rel(file)}: у {target} нет параметра {name}')
    reference = by_language['python']
    for language, names in by_language.items():
        for missing in sorted(reference - names):
            problem(f'examples/{language}: нет скрипта {missing}')
        for extra in sorted(names - reference):
            problem(f'examples/{language}: лишний скрипт {extra}, его нет у Python')


# Рецепты вызывают ручки через свои функции, поэтому пути и параметры перечислены здесь и сверяются с описанием и текстом.
RECIPES = {
    'recipes/csv-clean/clean.py': [('GET', '/parse', {'q', 'top_k', 'extended', 'scope'}),
                                   ('POST', '/parse/batch', {'addresses', 'top_k', 'scope'}),
                                   ('GET', '/demo/parse', {'q', 'top_k', 'extended', 'scope'})],
    'recipes/autocomplete-form/server.mjs': [('GET', '/suggest', {'q', 'limit'}), ('GET', '/parse', {'q', 'top_k'}),
                                             ('GET', '/demo/suggest', {'q', 'limit'}), ('GET', '/demo/parse', {'q', 'top_k'})],
}


def check_recipes(operations):
    for name, expected in RECIPES.items():
        source = (ROOT / name).read_text(encoding='utf8')
        for method, path, names in expected:
            key = (method, path)
            if key not in operations:
                problem(f'{name}: в описании нет {method} {path}')
                continue
            for parameter in sorted(names - operations[key]):
                problem(f'{name}: у {path} нет параметра {parameter}')
            if not path.startswith('/demo') and f"'{path}'" not in source:
                problem(f'{name}: путь {path} из списка проверки не найден в тексте')
            for parameter in names:
                if not re.search(rf'\b{parameter}\b', source):
                    problem(f'{name}: параметр {parameter} из списка проверки не найден в тексте')


def check_text_files():
    keys = re.compile(r'\b[0-9a-f]{48}\b', re.I)
    for file in sorted(ROOT.rglob('*')):
        if not file.is_file() or '.git' in file.parts or '.venv' in file.parts or file.suffix not in TEXT_SUFFIXES:
            continue
        text = file.read_text(encoding='utf8')
        if keys.search(text):
            problem(f'{rel(file)}: похоже на ключ API (48 шестнадцатеричных знаков)')
        if '\u0451' in text.lower():
            problem(f'{rel(file)}: есть буква «е с точками», в текстах проекта всегда «е»')


def main():
    spec = json.loads(SPEC_JSON.read_text(encoding='utf8'))
    operations = spec_operations(spec)
    check_yaml_equals_json(spec)
    check_postman(operations)
    check_examples(operations)
    check_recipes(operations)
    check_postman_masks()
    check_license_and_readmes()
    check_text_files()
    if problems:
        print('\n'.join(problems))
        sys.exit(1)
    print(f'Проверено: {len(operations)} ручек описания, коллекция Postman, примеры на {len(LANGUAGES)} языках, рецепты')


if __name__ == '__main__':
    main()
