// Подсказки квартир: GET /suggest с units=true.
// Когда в вводе есть «кв» и дом найден, в списке подсказок появляются kind = "apartment". По умолчанию units=false.
import { call } from './qaida.mjs';

const answer = await call('/suggest', { params: { q: 'астана проспект туран 46а кв 1', units: 'true', limit: 5 } });
for (const item of answer.suggestions) console.log(item.kind, '—', item.text_ru);
