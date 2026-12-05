// Подсказки по стране с короткой подписью: GET /suggest/compact/extended (нужен ключ).
// То же, что /suggest/extended, но text_ru и text_kz короткие, как у /suggest/compact.
import { KEY, call } from './qaida.mjs';

if (!KEY) {
  console.error('Задайте QAIDA_API_KEY: у /suggest/compact/extended нет демо-варианта');
  process.exit(1);
}
const answer = await call('/suggest/compact/extended', { params: { q: 'достык 8', limit: 3 } });
for (const item of answer.suggestions) console.log(item.kind, '—', item.text_ru);
console.log('search:', answer.search.mode, '| гипотеза:', answer.search.hypothesis);
