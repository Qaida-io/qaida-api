// Сервер формы с автодополнением адреса: отдает index.html и проксирует /suggest и /parse в Qaida API.
// Node.js 18+, без зависимостей:  node server.mjs   → http://127.0.0.1:3000
//
// QAIDA_API_KEY не задан — запросы идут в открытое демо /demo/* (без ключа, лимит по IP, сокращенный ответ);
// задан — в боевые ручки. Ключ читается из окружения и в браузер не попадает: страница ходит только на этот сервер.
import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';

const BASE = process.env.QAIDA_API_URL ?? 'https://api.qaida.io';
const KEY = process.env.QAIDA_API_KEY;
const PORT = Number(process.env.PORT ?? 3000);
const HOST = process.env.HOST ?? '127.0.0.1'; // наружу не открывайте: прокси тратит лимит вашего ключа
const PREFIX = KEY ? '' : '/demo';
const page = await readFile(new URL('./index.html', import.meta.url));

function send(response, status, body, headers = {}) {
  response.writeHead(status, { 'Cache-Control': 'no-store', ...headers });
  response.end(body);
}

const json = { 'Content-Type': 'application/json; charset=utf-8' };

// Запрос в Qaida API с таймаутом 5 секунд; при обрыве соединения один повтор. Статус и Retry-After передаются браузеру как есть.
async function forward(path, params, response) {
  const url = new URL(BASE + PREFIX + path);
  for (const [name, value] of Object.entries(params)) url.searchParams.set(name, value);
  for (let attempt = 1; ; attempt++) {
    try {
      const upstream = await fetch(url, { headers: KEY ? { 'X-Api-Key': KEY } : {}, signal: AbortSignal.timeout(5000) });
      const headers = { ...json };
      if (upstream.headers.has('Retry-After')) headers['Retry-After'] = upstream.headers.get('Retry-After');
      return send(response, upstream.status, await upstream.text(), headers);
    } catch (error) {
      console.error(`${path}: ${error.cause?.code ?? error.name}`);
      if (attempt === 2) return send(response, 502, JSON.stringify({ detail: 'Qaida API недоступен' }), json);
    }
  }
}

createServer((request, response) => {
  const url = new URL(request.url, 'http://localhost');
  if (request.method !== 'GET') return send(response, 405, 'Только GET');
  if (url.pathname === '/') return send(response, 200, page, { 'Content-Type': 'text/html; charset=utf-8' });

  // Из браузера принимаем только q (и limit у подсказок, до 8, как в демо): остальные параметры ручек не пропускаем.
  const q = (url.searchParams.get('q') ?? '').trim();
  if (!['/suggest', '/parse'].includes(url.pathname)) return send(response, 404, 'Не найдено');
  if (q.length < 1 || q.length > 200) return send(response, 400, JSON.stringify({ detail: 'q: от 1 до 200 знаков' }), json);
  if (url.pathname === '/suggest') {
    const limit = Math.min(8, Math.max(1, Number(url.searchParams.get('limit')) || 5));
    return forward('/suggest', { q, limit }, response);
  }
  return forward('/parse', { q, top_k: 1 }, response);
}).listen(PORT, HOST, () => {
  console.log(`http://${HOST}:${PORT} — ${KEY ? 'с ключом, боевые ручки' : 'без ключа, открытое демо /demo/*'}`);
});
