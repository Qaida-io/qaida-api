// Здания рядом с точкой: GET /nearby.
import { call } from './qaida.mjs';

const answer = await call('/nearby', { params: { lat: 51.14006, lon: 71.4133, limit: 2, radius_m: 100 } });
for (const result of answer.results) console.log(`${result.distance_m} м —`, result.full_path_rus);
