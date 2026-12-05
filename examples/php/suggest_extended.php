<?php
// Подсказки с поиском по стране: GET /suggest/extended (без ключа — /demo/suggest/extended).
require __DIR__ . '/qaida.php';

// Города в строке нет: улицы и дома берутся по всей стране.
$answer = qaida_call('/suggest/extended', ['q' => 'достык 8', 'limit' => 3]);
foreach ($answer['suggestions'] as $item) {
    echo "{$item['kind']} — {$item['text_ru']}\n";
}

// Блок search есть в каждом ответе /extended.
echo 'search: ', $answer['search']['mode'], ' | гипотеза: ', $answer['search']['hypothesis'] ?? 'нет', "\n";
