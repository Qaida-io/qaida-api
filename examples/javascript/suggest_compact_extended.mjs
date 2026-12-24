// Подсказки по стране с короткой подписью: GET /suggest/compact/extended.
// То же, что /suggest/extended, но text_ru и text_kz короткие, как у /suggest/compact.
import { call } from './qaida.mjs';

const answer = await call('/suggest/compact/extended', { params: { q: 'достык 8', limit: 3 } });
for (const item of answer.suggestions) console.log(item.kind, '—', item.text_ru);
console.log('search:', answer.search.mode, '| гипотеза:', answer.search.hypothesis);
