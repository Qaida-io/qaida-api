// Пакетный разбор до 100 адресов: POST /parse/batch (нужен ключ с правом на пакетную обработку).
import { call } from './qaida.mjs';

const answer = await call('/parse/batch', { body: { addresses: ['достык 89б', 'астана кабанбай батыра 11/5'], scope: 'алматы' } });
for (const item of answer.items) {
  const best = item.results[0];
  console.log(item.address, '→', best ? best.full_path_rus : 'не найден', '| scope_conflict:', item.scope_conflict);
}
