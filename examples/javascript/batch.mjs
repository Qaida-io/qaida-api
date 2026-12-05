// Пакетный разбор до 100 адресов: POST /parse/batch (нужен ключ с правом на пакетную обработку).
import { KEY, call } from './qaida.mjs';

if (!KEY) {
  console.error('Задайте QAIDA_API_KEY: у /parse/batch нет демо-варианта');
  process.exit(1);
}
const answer = await call('/parse/batch', { body: { addresses: ['достык 89б', 'астана кабанбай батыра 11/5'], scope: 'алматы' } });
for (const item of answer.items) {
  const best = item.results[0];
  console.log(item.address, '→', best ? best.full_path_rus : 'не найден', '| scope_conflict:', item.scope_conflict);
}
