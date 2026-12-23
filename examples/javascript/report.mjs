// Паспорт объекта недвижимости по РКА или адресу: GET /report (без ключа — /demo/report).
import { call } from './qaida.mjs';

// Адрес дома; чтобы получить квартиру, добавьте ее номер: «..., кв. 45».
const answer = await call('/report', { params: { q: 'астана проспект туран 46а' } });
const match = answer.match;                         // у запроса по РКА блока match нет
const confirmed = !match || (match.level === 'house' && !['partial', 'ambiguous'].includes(match.type) && !match.ambiguous);
console.log(answer.object.address_ru, confirmed ? '' : '(проверьте адрес: совпадение неточное)');
console.log('объект:', answer.object_status, '| год постройки:', answer.building.year_built, '| этажей:', answer.building.floors);

// building_only — найдено только здание: записи его квартир не считаются, число сделок равно 0.
if (answer.object_status === 'found') {
  const deals = answer.deals;
  console.log('сделок:', deals.count, '| первая:', deals.first_date, '| последняя:', deals.last_date);
}

// Поле по дополнительному доступу приходит строкой '*****'; null — сделок для медианы мало.
for (const [title, level] of [['дом', 'building'], ['район', 'kato'], ['регион', 'region']]) {
  const price = answer.prices[level];
  if (price === '*****') console.log(`медиана цены за м², ${title}: по дополнительному доступу`);
  else if (price?.median_m2 == null) console.log(`медиана цены за м², ${title}: нет данных`);
  else console.log(`медиана цены за м², ${title}:`, price.median_m2, '| сделок:', price.n);
}
