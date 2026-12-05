<?php
// Подсказки квартир: GET /suggest с units=true (нужен ключ).
// Когда в вводе есть «кв» и дом найден, в списке подсказок появляются kind = "apartment". По умолчанию units=false.
require __DIR__ . '/qaida.php';

if (qaida_key() === null) {
    fwrite(STDERR, "Задайте QAIDA_API_KEY: у параметра units нет демо-варианта\n");
    exit(1);
}
$answer = qaida_call('/suggest', ['q' => 'астана проспект туран 46а кв 1', 'units' => 'true', 'limit' => 5]);
foreach ($answer['suggestions'] as $item) {
    echo "{$item['kind']} — {$item['text_ru']}\n";
}
