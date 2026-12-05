// Адрес по коду реестра (новый индекс, РКА, старый индекс): GET /lookup.
import { call } from './qaida.mjs';

const answer = await call('/lookup', { params: { q: 'Z05T9X8' } });
console.log('найдено по:', answer.matched_by, '| зданий:', answer.house_count);
console.log(answer.results[0].full_path_rus);
