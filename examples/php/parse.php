<?php
// Разбор адреса: GET /parse.
require __DIR__ . '/qaida.php';

$answer = qaida_call('/parse', ['q' => 'астана кабанбай батыра 11/5', 'top_k' => 1]);
foreach ($answer['results'] as $result) {
    [$lon, $lat] = $result['point']; // порядок [lon, lat], как в GeoJSON
    $confirmed = var_export(qaida_confirmed($result), true);
    echo "{$result['full_path_rus']} ($lat, $lon) подтвержден: $confirmed\n";
    foreach ($result['hierarchy'] as $node) {
        if ($node['type'] === 'building') {
            echo "индекс: {$node['postcode']} | РКА: {$node['rca']}\n";
        }
    }
}

// Город известен заранее — передайте его в scope.
$answer = qaida_call('/parse', ['q' => 'достык 89б', 'scope' => 'алматы', 'top_k' => 1]);
echo $answer['results'][0]['full_path_rus'], ' | scope_conflict: ', var_export($answer['scope_conflict'], true), "\n";
