// Минимальный клиент Qaida API на fetch (Node.js 18+).
//
// Ключ API берется из QAIDA_API_KEY и уходит в заголовке X-Api-Key; без ключа пример печатает подсказку и ничего не
// вызывает. Ключ держите на сервере, не в коде страницы:
// браузерные запросы с чужих доменов блокирует CORS.
const BASE = process.env.QAIDA_API_URL ?? 'https://api.qaida.io';
const KEY = process.env.QAIDA_API_KEY;
if (!KEY) {
  console.error('Задайте QAIDA_API_KEY: бесплатный ключ выдается в кабинете https://qaida.io');
  process.exit(1);
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// GET (или POST с телом body) на ручку path.
// Таймаут 5 секунд. Повторяет только 429 и 503, выждав Retry-After: остальные коды при повторе вернутся теми же.
export async function call(path, { params, body, retries = 3 } = {}) {
  const url = new URL(BASE + path);
  for (const [name, value] of Object.entries(params ?? {})) url.searchParams.set(name, value); // кириллица кодируется здесь
  const headers = { 'X-Api-Key': KEY };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  for (let attempt = 1; ; attempt++) {
    const response = await fetch(url, {
      method: body === undefined ? 'GET' : 'POST',
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(5000),
    });
    if (response.ok) return response.json();
    if ([429, 503].includes(response.status) && attempt < retries) {
      await sleep(Number(response.headers.get('Retry-After') ?? 1) * 1000);
      continue;
    }
    throw new Error(`${response.status}: ${await response.text()}`);
  }
}

// Адрес подтвержден до здания: match.level === 'house' и match.type !== 'partial'.
// Блок match убран параметром exclude=match — вернется null.
export function confirmed(result) {
  const { match } = result;
  return match ? match.level === 'house' && match.type !== 'partial' : null;
}
