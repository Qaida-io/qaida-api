// Разбор адреса: GET /parse.
import { call, confirmed } from './qaida.mjs';

let answer = await call('/parse', { params: { q: 'астана кабанбай батыра 11/5', top_k: 1 } });
for (const result of answer.results) {
  const [lon, lat] = result.point; // порядок [lon, lat], как в GeoJSON
  console.log(result.full_path_rus, `(${lat}, ${lon})`, 'подтвержден:', confirmed(result));
  const building = result.hierarchy.find((node) => node.type === 'building');
  console.log('индекс:', building.postcode, '| РКА:', building.rca);
}

// Город известен заранее — передайте его в scope.
answer = await call('/parse', { params: { q: 'достык 89б', scope: 'алматы', top_k: 1 } });
console.log(answer.results[0].full_path_rus, '| scope:', answer.scope, '| scope_conflict:', answer.scope_conflict);
