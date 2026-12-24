// Подсказки с короткой подписью: GET /suggest/compact.
// Те же подсказки, что у /suggest, но text_ru и text_kz без «Республика Казахстан» и с короткими типами.
import { call } from './qaida.mjs';

const answer = await call('/suggest/compact', { params: { q: 'алматы абылай х', limit: 3 } });
for (const item of answer.suggestions) console.log(item.kind, '—', item.text_ru);
