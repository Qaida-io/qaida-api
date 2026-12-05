<?php
// Разбор адреса с поиском по стране: GET /parse/extended (без ключа — /demo/parse/extended).
require __DIR__ . '/qaida.php';

// Города в строке нет: улицу «Достык» ищем по всей стране, кандидатов несколько.
$answer = qaida_call('/parse/extended', ['q' => 'достык 8', 'top_k' => 3]);
foreach ($answer['results'] as $result) {
    [$lon, $lat] = $result['point']; // порядок [lon, lat], как в GeoJSON
    echo "{$result['full_path_rus']} ($lat, $lon)\n";
}

// Блок search есть в каждом ответе /extended: как прочитана строка.
$search = $answer['search'];
echo 'search: ', $search['mode'], ' | гипотеза: ', $search['hypothesis'] ?? 'нет',
    ' | полнота: ', var_export($search['complete'] ?? null, true),
    ' | отброшено слов: ', count($search['dropped'] ?? []), "\n";
