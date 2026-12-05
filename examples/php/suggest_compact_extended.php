<?php
// Подсказки по стране с короткой подписью: GET /suggest/compact/extended (нужен ключ).
// То же, что /suggest/extended, но text_ru и text_kz короткие, как у /suggest/compact.
require __DIR__ . '/qaida.php';

if (qaida_key() === null) {
    fwrite(STDERR, "Задайте QAIDA_API_KEY: у /suggest/compact/extended нет демо-варианта\n");
    exit(1);
}
$answer = qaida_call('/suggest/compact/extended', ['q' => 'достык 8', 'limit' => 3]);
foreach ($answer['suggestions'] as $item) {
    echo "{$item['kind']} — {$item['text_ru']}\n";
}
echo 'search: ', $answer['search']['mode'], ' | гипотеза: ', $answer['search']['hypothesis'] ?? 'нет', "\n";
