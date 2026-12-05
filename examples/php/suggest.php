<?php
// Подсказки по частичному вводу: GET /suggest.
require __DIR__ . '/qaida.php';

$answer = qaida_call('/suggest', ['q' => 'алматы абылай х', 'limit' => 3]);
foreach ($answer['suggestions'] as $item) {
    echo "{$item['kind']} — {$item['text_ru']}\n";
}
