<?php
// Подсказки внутри города: GET /suggest/city.
// Город передается отдельным полем scope (название, код КАТО или UID), в строку q его не клеим. scope обязателен.
require __DIR__ . '/qaida.php';

$answer = qaida_call('/suggest/city', ['q' => 'туран 4', 'scope' => 'астана', 'limit' => 3]);
echo "scope: {$answer['scope']['name_ru']} | КАТО: {$answer['scope']['kato']}\n";
foreach ($answer['suggestions'] as $item) {
    echo "{$item['kind']} — {$item['text_ru']}\n";
}
