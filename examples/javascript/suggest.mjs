// Подсказки по частичному вводу: GET /suggest.
import { call } from './qaida.mjs';

const answer = await call('/suggest', { params: { q: 'алматы абылай х', limit: 3 } });
for (const item of answer.suggestions) console.log(item.kind, '—', item.text_ru);
