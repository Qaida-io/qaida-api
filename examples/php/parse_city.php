<?php
// Разбор адреса внутри города: GET /parse/city (нужен ключ).
// Город передается отдельным полем scope (название, код КАТО или UID), в строку q его не клеим. scope обязателен.
require __DIR__ . '/qaida.php';

if (qaida_key() === null) {
    fwrite(STDERR, "Задайте QAIDA_API_KEY: у /parse/city нет демо-варианта\n");
    exit(1);
}
$answer = qaida_call('/parse/city', ['q' => 'проспект туран 46а', 'scope' => 'астана', 'top_k' => 1]);
$scope = $answer['scope']; // как сервис понял scope
echo "scope: {$scope['name_ru']} | КАТО: {$scope['kato']} | распознан по: {$scope['matched_by']}\n";
foreach ($answer['results'] as $result) {
    [$lon, $lat] = $result['point'];
    echo "{$result['full_path_rus']} ($lat, $lon)\n";
}
