// Подсказки внутри города: GET /suggest/city.
// Город передается отдельным полем scope (название, код КАТО или UID), в строку q его не клеим. scope обязателен.
import { call } from './qaida.mjs';

const answer = await call('/suggest/city', { params: { q: 'туран 4', scope: 'астана', limit: 3 } });
console.log('scope:', answer.scope.name_ru, '| КАТО:', answer.scope.kato);
for (const item of answer.suggestions) console.log(item.kind, '—', item.text_ru);
