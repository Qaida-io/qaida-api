// Разбор адреса с поиском по стране: GET /parse/extended (без ключа — /demo/parse/extended).
import { call } from './qaida.mjs';

// Города в строке нет: улицу «Достык» ищем по всей стране, кандидатов несколько.
const answer = await call('/parse/extended', { params: { q: 'достык 8', top_k: 3 } });
for (const result of answer.results) {
  const [lon, lat] = result.point; // порядок [lon, lat], как в GeoJSON
  console.log(result.full_path_rus, `(${lat}, ${lon})`);
}

// Блок search есть в каждом ответе /extended: как прочитана строка.
const { search } = answer;
console.log('search:', search.mode, '| гипотеза:', search.hypothesis, '| полнота:', search.complete, '| отброшено слов:', search.dropped);
