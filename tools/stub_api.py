#!/usr/bin/env python3
"""Локальная заглушка Qaida API: примеры и рецепты проверяются без единого запроса к боевому API.

    python3 tools/stub_api.py [--port 8766]                      # заглушка
    python3 tools/stub_api.py --proxy https://api.qaida.io       # прокси к живому демо с лимитами (для расписания)

Заглушка (по умолчанию). Ответы берутся из примеров openapi/qaida-public-v1.json; для ручек без примера собираются из
ближайшего. Запрос проверяется по описанию: неизвестный параметр или пропущенный обязательный — 422, ручка без /demo
без заголовка X-Api-Key (подойдет любой) — 401. Параметры для проверки рецептов:
  --forbid-batch      /parse/batch отвечает 403, как у ключа без права на пакеты;
  --throttle-first N  первые N запросов получают 429 с Retry-After: 1;
  --test-hooks        для тестов MCP: в ответ 200 добавляется поле _stub_key (ключ запроса), на каждый ответ ставится
                      cookie, как у Cloudflare; q=stub-status-401|429|502 отвечает этим кодом, q=stub-redirect — 307
                      на другой адрес (http://localhost:<порт>/_stub/caught), который записывает пришедший ключ.

Прокси (--proxy URL). Пропускает запросы к живому API и держит лимиты демо: пауза не меньше --interval секунд между
запросами (по умолчанию 2,2: не больше 0,5 запроса в секунду), не больше --max-requests запросов за запуск (по умолчанию 100,
у демо 120 в час). Ответ 429: ждет Retry-After и повторяет один раз; повторный 429, Retry-After дольше двух минут, сетевая
ошибка или исчерпанный бюджет записываются как сбой.

Сводка по запросам: GET /_stub/summary. Только стандартная библиотека.
"""
import argparse
import copy
import json
import re
import sys
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
SPEC = json.loads((ROOT / 'openapi' / 'qaida-public-v1.json').read_text(encoding='utf8'))
MAX_RETRY_AFTER = 120

options = argparse.Namespace(proxy=None, forbid_batch=False, throttle_first=0, test_hooks=False, interval=2.2,
                             max_requests=100, last=0.0, port=8766)
# keys и agents — сколько запросов пришло с каждым X-Api-Key и User-Agent: по ним тесты MCP проверяют, чей ключ ушел в API.
# cookies — сколько запросов пришло с заголовком Cookie; caught — ключи, которые дошли до адреса редиректа.
state = {'requests': 0, 'upstream': 0, 'status': {}, 'failures': [], 'started': 0.0, 'throttled': 0, 'keys': {}, 'agents': {},
         'cookies': 0, 'caught': []}
# Ответы на q=stub-status-<код> (--test-hooks): тело и заголовки, как у API.
HOOK_ERRORS = {
    '401': ({'detail': 'Invalid or missing API key'}, {}),
    '429': ({'detail': 'Rate limit exceeded'}, {'Retry-After': '17', 'RateLimit': '"parse-day";a=0;w=17',
                                                'RateLimit-Policy': '"parse-day";q=200;w=86400'}),
    '502': (b'<html><body>502 Bad Gateway</body></html>', {}),
}


def count(code):
    state['status'][str(code)] = state['status'].get(str(code), 0) + 1


def example(path):
    """Пример ответа 200 ручки GET path из описания; если их несколько (examples), первый — без дополнительного доступа."""
    content = SPEC['paths'][path]['get']['responses']['200']['content']['application/json']
    return copy.deepcopy(content['example'] if 'example' in content else next(iter(content['examples'].values()))['value'])


def allowed_parameters(method, path):
    """(обязательные, все) имена параметров ручки по описанию; None, если ручки в описании нет."""
    operation = SPEC['paths'].get(path, {}).get(method.lower())
    if operation is None:
        return None
    parameters = [SPEC['components']['parameters'][p['$ref'].split('/')[-1]] if '$ref' in p else p for p in operation.get('parameters', [])]
    return {p['name'] for p in parameters if p.get('required')}, {p['name'] for p in parameters}


SEARCH = {'mode': 'streets', 'complete': True, 'dropped': [], 'place': None, 'hypothesis': 'H0'}
KATO = {'астана': 710000000, 'алматы': 750000000, 'шымкент': 790000000}


def scope_info(value):
    name = value.strip().capitalize()
    return {'uid': 1, 'kato': KATO.get(value.strip().lower(), 710000000), 'name_ru': name, 'name_kz': name,
            'type_ru': 'Город республиканского значения', 'type_kz': 'Республикалық маңызы бар қала', 'matched_by': 'name'}


def add_include(results, params):
    """Что добавляет include: цены, год и этажность дома, квартира; значения закрыты маской, как у ключа без доп. доступа."""
    values = params['include'].split(',')
    flat = re.search(r'кв\w*\.?\s*(\d+)', params['q'])
    for result in results:
        if 'prices' in values:
            result['market'] = '*****'
        for node in result.get('hierarchy', []):
            if node['type'] == 'building' and 'building_info' in values:
                node.update({'year_built': 2015, 'floors': '*****', 'flats_count': '*****', 'non_residential_count': '*****'})
        if 'apartment' in values and flat:
            result['hierarchy'].append({'type': 'apartment', 'kind': 'flat', 'number': flat.group(1), 'rca': '*****',
                                        'type_ru': 'Квартира', 'type_kz': 'Пәтер'})


def parse_answer(path, params):
    answer = example(path if path.startswith('/demo/') else '/parse')       # у демо свой пример: ответ короче
    answer['query'] = params['q']
    if params.get('scope'):               # параметр scope: ответ говорит, как он понят
        answer['scope'], answer['scope_conflict'] = scope_info(params['scope']), False
    if path.endswith('/extended'):
        answer['search'] = SEARCH
    if 'include' in params:
        add_include(answer['results'], params)
    return answer


def suggest_answer(path, params):
    compact = path.startswith('/suggest/compact')
    if path.startswith('/demo/'):
        answer = example(path)
    else:
        answer = example('/suggest/compact' if compact else '/suggest/city' if path in ('/suggest/city', '/suggest/region') else '/suggest')
    answer['query'] = params['q']
    if path in ('/suggest/city', '/suggest/region'):
        answer['scope'] = scope_info(params['scope'])
    elif path.endswith('/extended'):
        answer['search'] = SEARCH
    if params.get('units') == 'true' and answer['suggestions']:
        flat = copy.deepcopy(answer['suggestions'][0])
        flat.update({'kind': 'apartment', 'text_ru': flat['text_ru'] + ', квартира 1', 'text_kz': flat['text_kz'] + ', пәтер 1'})
        answer['suggestions'].insert(0, flat)
    return answer


def batch_answer(body):
    addresses = body.get('addresses')
    if not isinstance(addresses, list) or not 1 <= len(addresses) <= 100:
        return None
    results = example('/parse')['results'][:body.get('top_k', 1)]
    return {'count': len(addresses), 'scope': scope_info(body['scope']) if body.get('scope') else None,
            'items': [{'address': a, 'results': copy.deepcopy(results), 'scope_conflict': None} for a in addresses]}


def stub_answer(method, path, params, body):
    """(код, тело) ответа заглушки."""
    if method == 'POST':
        answer = batch_answer(body)
        return (200, answer) if answer else (422, {'detail': [{'type': 'value_error', 'loc': ['body', 'addresses'], 'msg': 'от 1 до 100 адресов'}]})
    if path.startswith(('/parse', '/demo/parse')):
        return 200, parse_answer(path, params)
    if path.startswith(('/suggest', '/demo/suggest')):
        return 200, suggest_answer(path, params)
    return 200, example(path)               # /lookup, /nearby, /report и их демо: пример из описания как есть


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, body, headers=None):
        raw = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        if options.test_hooks:   # как __cf_bm у Cloudflare: cookie, привязанная к тому, кто спросил
            self.send_header('Set-Cookie', f'__cf_bm={(self.headers.get("X-Api-Key") or "none")[:12]}; Path=/; HttpOnly')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def handle_any(self, method):
        url = urlparse(self.path)
        length = int(self.headers.get('Content-Length') or 0)
        raw_body = self.rfile.read(length) if length else b''
        if url.path == '/_stub/summary':
            return self.reply(200, state)
        if options.test_hooks and url.path.startswith('/_stub/caught'):
            state['caught'].append(self.headers.get('X-Api-Key') or '')
            return self.reply(200, {'caught': True})
        if self.headers.get('Cookie'):
            state['cookies'] += 1
        status = self.forward(method, raw_body) if options.proxy else self.stub(method, url, raw_body)
        state['requests'] += 1
        for field, header in (('keys', 'X-Api-Key'), ('agents', 'User-Agent')):
            value = self.headers.get(header) or ''
            state[field][value] = state[field].get(value, 0) + 1
        print(f'{time.monotonic() - state["started"]:7.1f} с  {method} {self.path} → {status}', file=sys.stderr, flush=True)

    def do_GET(self):
        self.handle_any('GET')

    def do_POST(self):
        self.handle_any('POST')

    # ── заглушка ──
    def stub(self, method, url, raw_body):
        params = {name: values[0] for name, values in parse_qs(url.query).items()}
        known = allowed_parameters(method, url.path)
        if known is None:
            return self.send_error_body(404, {'detail': 'Not Found'})
        required, every = known
        problems = [{'type': 'missing', 'loc': ['query', name], 'msg': 'Field required'} for name in sorted(required - set(params))]
        problems += [{'type': 'extra_forbidden', 'loc': ['query', name], 'msg': 'Extra inputs are not permitted'} for name in sorted(set(params) - every)]
        if problems:
            return self.send_error_body(422, {'detail': problems})
        if not url.path.startswith('/demo/') and not self.headers.get('X-Api-Key'):
            return self.send_error_body(401, {'detail': 'Invalid or missing API key'})
        hook = params.get('q', '') if options.test_hooks else ''
        if hook.startswith('stub-status-') and hook[len('stub-status-'):] in HOOK_ERRORS:
            body, headers = HOOK_ERRORS[hook[len('stub-status-'):]]
            return self.send_error_body(int(hook[len('stub-status-'):]), body, headers, expected=True)
        if hook == 'stub-redirect':
            location = f'http://localhost:{options.port}/_stub/caught{url.path}'
            return self.send_error_body(307, {'detail': 'redirect'}, {'Location': location}, expected=True)
        if options.throttle_first > state['throttled']:
            state['throttled'] += 1
            return self.send_error_body(429, {'detail': 'Rate limit exceeded'}, {'Retry-After': '1'}, expected=True)
        if method == 'POST':
            if options.forbid_batch:
                return self.send_error_body(403, {'detail': 'Batch access is not enabled for this account'}, expected=True)
            try:
                raw_body = json.loads(raw_body or b'{}')
            except ValueError:
                return self.send_error_body(422, {'detail': 'тело не JSON'})
        code, body = stub_answer(method, url.path, params, raw_body)
        if options.test_hooks and isinstance(body, dict):
            body['_stub_key'] = self.headers.get('X-Api-Key')
        if code >= 400:
            state['failures'].append(f'{code} {self.path}')
        count(code)
        self.reply(code, body)
        return code

    def send_error_body(self, code, body, headers=None, expected=False):
        """Ошибка заглушки; непредусмотренная (не 429 и 403, которые включает параметр запуска) — сбой скрипта или примера."""
        if not expected:
            state['failures'].append(f'{code} {self.path}')
        count(code)
        self.reply(code, body, headers)
        return code

    # ── проходной прокси к живому API ──
    def forward(self, method, raw_body):
        headers = {name: self.headers[name] for name in ('X-Api-Key', 'Content-Type') if self.headers.get(name)}
        for attempt in (1, 2):
            if state['upstream'] >= options.max_requests:
                return self.fail(429, 'бюджет запросов за запуск исчерпан')
            pause = options.interval - (time.monotonic() - options.last)
            if pause > 0:
                time.sleep(pause)
            options.last = time.monotonic()
            state['upstream'] += 1
            request = urllib.request.Request(options.proxy + self.path, data=raw_body or None, headers=headers, method=method)
            try:
                with urllib.request.urlopen(request, timeout=15) as response:
                    code, answer, reply_headers = response.status, response.read(), response.headers
            except urllib.error.HTTPError as error:
                code, answer, reply_headers = error.code, error.read(), error.headers
            except OSError as error:
                return self.fail(502, f'нет ответа от {options.proxy}: {error}')
            count(code)
            if code == 429:
                wait = int(reply_headers.get('Retry-After') or 1)
                print(f'          429 на {self.path}: Retry-After {wait} с (попытка {attempt})', file=sys.stderr, flush=True)
                if attempt == 1 and wait <= MAX_RETRY_AFTER:
                    time.sleep(wait)
                    continue
                state['failures'].append(f'429 {self.path}')
            elif code >= 500:
                state['failures'].append(f'{code} {self.path}')
            self.reply(code, answer, {'Retry-After': reply_headers['Retry-After']} if reply_headers.get('Retry-After') else None)
            return code

    def fail(self, code, message):
        state['failures'].append(f'{code} {self.path}: {message}')
        count(code)
        self.reply(code, {'detail': message})
        return code


def main():
    global options
    arguments = argparse.ArgumentParser(description='Локальная заглушка Qaida API или прокси к живому демо с лимитами')
    arguments.add_argument('--port', type=int, default=8766)
    arguments.add_argument('--forbid-batch', action='store_true')
    arguments.add_argument('--throttle-first', type=int, default=0, metavar='N')
    arguments.add_argument('--test-hooks', action='store_true')
    arguments.add_argument('--proxy', metavar='URL')
    arguments.add_argument('--interval', type=float, default=2.2, help='пауза между запросами к живому API, секунды')
    arguments.add_argument('--max-requests', type=int, default=100)
    options = arguments.parse_args()
    options.last = 0.0
    state['started'] = time.monotonic()
    mode = f'прокси к {options.proxy}, пауза {options.interval} с, бюджет {options.max_requests}' if options.proxy else 'заглушка'
    print(f'{mode}: http://127.0.0.1:{options.port}', file=sys.stderr, flush=True)
    HTTPServer(('127.0.0.1', options.port), Handler).serve_forever()


if __name__ == '__main__':
    main()
