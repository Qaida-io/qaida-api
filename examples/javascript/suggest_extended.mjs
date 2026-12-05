// Подсказки с поиском по стране: GET /suggest/extended (без ключа — /demo/suggest/extended).
import { call } from './qaida.mjs';

// Города в строке нет: улицы и дома берутся по всей стране.
const answer = await call('/suggest/extended', { params: { q: 'достык 8', limit: 3 } });
for (const item of answer.suggestions) console.log(item.kind, '—', item.text_ru);

// Блок search есть в каждом ответе /extended.
console.log('search:', answer.search.mode, '| гипотеза:', answer.search.hypothesis);
