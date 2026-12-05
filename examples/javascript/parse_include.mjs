// Разбор с дополнительными данными: GET /parse с include=prices,building_info,apartment (нужен ключ).
// prices — цены за м², building_info — год постройки и этажность, apartment — узел квартиры в hierarchy.
// Поля по дополнительному доступу (п. 3.6 Условий) без него приходят строкой "*****".
import { KEY, call } from './qaida.mjs';

if (!KEY) {
  console.error('Задайте QAIDA_API_KEY: у параметра include нет демо-варианта');
  process.exit(1);
}
const answer = await call('/parse', {
  params: { q: 'астана проспект туран 46а кв 12', include: 'prices,building_info,apartment', top_k: 1 },
});
for (const result of answer.results) {
  console.log(result.full_path_rus);
  console.log('цены за м²:', result.market);
  for (const node of result.hierarchy) {
    if (node.type === 'building') console.log('год:', node.year_built, '| этажей:', node.floors, '| квартир:', node.flats_count);
    else if (node.type === 'apartment') console.log('помещение:', node.type_ru, node.number, '| РКА:', node.rca);
  }
}
