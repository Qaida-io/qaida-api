<?php
// Подсказки с короткой подписью: GET /suggest/compact.
// Те же подсказки, что у /suggest, но text_ru и text_kz без «Республика Казахстан» и с короткими типами.
require __DIR__ . '/qaida.php';

$answer = qaida_call('/suggest/compact', ['q' => 'алматы абылай х', 'limit' => 3]);
foreach ($answer['suggestions'] as $item) {
    echo "{$item['kind']} — {$item['text_ru']}\n";
}
