<?php
// Разбор с дополнительными данными: GET /parse с include=prices,building_info,apartment (нужен ключ).
// prices — цены за м², building_info — год постройки и этажность, apartment — узел квартиры в hierarchy.
// Поля по дополнительному доступу (п. 3.6 Условий) без него приходят строкой "*****".
require __DIR__ . '/qaida.php';

if (qaida_key() === null) {
    fwrite(STDERR, "Задайте QAIDA_API_KEY: у параметра include нет демо-варианта\n");
    exit(1);
}
$answer = qaida_call('/parse', ['q' => 'астана проспект туран 46а кв 12', 'include' => 'prices,building_info,apartment', 'top_k' => 1]);
foreach ($answer['results'] as $result) {
    echo $result['full_path_rus'], "\n";
    echo 'цены за м²: ', json_encode($result['market'] ?? null, JSON_UNESCAPED_UNICODE), "\n";
    foreach ($result['hierarchy'] as $node) {
        if ($node['type'] === 'building') {
            echo 'год: ', $node['year_built'] ?? 'нет', ' | этажей: ', json_encode($node['floors'] ?? null), ' | квартир: ', json_encode($node['flats_count'] ?? null), "\n";
        } elseif ($node['type'] === 'apartment') {
            echo "помещение: {$node['type_ru']} {$node['number']} | РКА: ", json_encode($node['rca'] ?? null), "\n";
        }
    }
}
