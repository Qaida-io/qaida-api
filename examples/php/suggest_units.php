<?php
// Подсказки квартир: GET /suggest с units=true.
// Когда в вводе есть «кв» и дом найден, в списке подсказок появляются kind = "apartment". По умолчанию units=false.
require __DIR__ . '/qaida.php';

$answer = qaida_call('/suggest', ['q' => 'астана проспект туран 46а кв 1', 'units' => 'true', 'limit' => 5]);
foreach ($answer['suggestions'] as $item) {
    echo "{$item['kind']} — {$item['text_ru']}\n";
}
