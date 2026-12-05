// Разбор адреса внутри города: GET /parse/city (нужен ключ).
// Город передается отдельным полем scope (название, код КАТО или UID), в строку q его не клеим. scope обязателен.
import { KEY, call } from './qaida.mjs';

if (!KEY) {
  console.error('Задайте QAIDA_API_KEY: у /parse/city нет демо-варианта');
  process.exit(1);
}
const answer = await call('/parse/city', { params: { q: 'проспект туран 46а', scope: 'астана', top_k: 1 } });
const { scope } = answer; // как сервис понял scope
console.log('scope:', scope.name_ru, '| КАТО:', scope.kato, '| распознан по:', scope.matched_by);
for (const result of answer.results) {
  const [lon, lat] = result.point;
  console.log(result.full_path_rus, `(${lat}, ${lon})`);
}
