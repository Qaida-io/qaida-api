#!/usr/bin/env python3
"""Проверка репозитория: описание, коллекция Postman, примеры и рецепты не расходятся.

    python3 tools/check_repo.py

Нужен PyYAML (pip install pyyaml). Проверяет:
  1. YAML-описание равно JSON-описанию.
  2. Коллекция Postman обращается только к путям и параметрам описания и равна сборке tools/build_postman.py.
  3. Каждый пример (curl, Python, JavaScript, PHP) и рецепты используют только пути и параметры описания;
     у каждого языка один и тот же набор скриптов.
  4. В файлах нет ключей API (48 шестнадцатеричных знаков) и буквы «е с точками» (в текстах проекта всегда «е»).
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
        if not file.is_file() or '.git' in file.parts or file.suffix not in TEXT_SUFFIXES:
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
    check_text_files()
    if problems:
        print('\n'.join(problems))
        sys.exit(1)
    print(f'Проверено: {len(operations)} ручек описания, коллекция Postman, примеры на {len(LANGUAGES)} языках, рецепты')


if __name__ == '__main__':
    main()
