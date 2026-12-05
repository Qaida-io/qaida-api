// Подсказки квартир: GET /suggest с units=true (нужен ключ).
// Когда в вводе есть «кв» и дом найден, в списке подсказок появляются kind = "apartment". По умолчанию units=false.
import { KEY, call } from './qaida.mjs';

if (!KEY) {
  console.error('Задайте QAIDA_API_KEY: у параметра units нет демо-варианта');
  process.exit(1);
}
const answer = await call('/suggest', { params: { q: 'астана проспект туран 46а кв 1', units: 'true', limit: 5 } });
for (const item of answer.suggestions) console.log(item.kind, '—', item.text_ru);
