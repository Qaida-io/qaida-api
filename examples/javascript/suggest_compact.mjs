// Подсказки с короткой подписью: GET /suggest/compact (нужен ключ).
// Те же подсказки, что у /suggest, но text_ru и text_kz без «Республика Казахстан» и с короткими типами.
import { KEY, call } from './qaida.mjs';

if (!KEY) {
  console.error('Задайте QAIDA_API_KEY: у /suggest/compact нет демо-варианта');
  process.exit(1);
}
const answer = await call('/suggest/compact', { params: { q: 'алматы абылай х', limit: 3 } });
for (const item of answer.suggestions) console.log(item.kind, '—', item.text_ru);
