// Подсказки внутри города: GET /suggest/city (нужен ключ).
// Город передается отдельным полем scope (название, код КАТО или UID), в строку q его не клеим. scope обязателен.
import { KEY, call } from './qaida.mjs';

if (!KEY) {
  console.error('Задайте QAIDA_API_KEY: у /suggest/city нет демо-варианта');
  process.exit(1);
}
const answer = await call('/suggest/city', { params: { q: 'туран 4', scope: 'астана', limit: 3 } });
console.log('scope:', answer.scope.name_ru, '| КАТО:', answer.scope.kato);
for (const item of answer.suggestions) console.log(item.kind, '—', item.text_ru);
