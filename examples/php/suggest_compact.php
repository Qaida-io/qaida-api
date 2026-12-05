<?php
// Подсказки с короткой подписью: GET /suggest/compact (нужен ключ).
// Те же подсказки, что у /suggest, но text_ru и text_kz без «Республика Казахстан» и с короткими типами.
require __DIR__ . '/qaida.php';

if (qaida_key() === null) {
    fwrite(STDERR, "Задайте QAIDA_API_KEY: у /suggest/compact нет демо-варианта\n");
    exit(1);
}
$answer = qaida_call('/suggest/compact', ['q' => 'алматы абылай х', 'limit' => 3]);
foreach ($answer['suggestions'] as $item) {
    echo "{$item['kind']} — {$item['text_ru']}\n";
}
