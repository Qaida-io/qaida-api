<?php
// Подсказки внутри города: GET /suggest/city (нужен ключ).
// Город передается отдельным полем scope (название, код КАТО или UID), в строку q его не клеим. scope обязателен.
require __DIR__ . '/qaida.php';

if (qaida_key() === null) {
    fwrite(STDERR, "Задайте QAIDA_API_KEY: у /suggest/city нет демо-варианта\n");
    exit(1);
}
$answer = qaida_call('/suggest/city', ['q' => 'туран 4', 'scope' => 'астана', 'limit' => 3]);
echo "scope: {$answer['scope']['name_ru']} | КАТО: {$answer['scope']['kato']}\n";
foreach ($answer['suggestions'] as $item) {
    echo "{$item['kind']} — {$item['text_ru']}\n";
}
