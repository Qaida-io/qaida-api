<?php
// Здания рядом с точкой: GET /nearby.
require __DIR__ . '/qaida.php';

$answer = qaida_call('/nearby', ['lat' => 51.14006, 'lon' => 71.4133, 'limit' => 2, 'radius_m' => 100]);
foreach ($answer['results'] as $result) {
    echo "{$result['distance_m']} м — {$result['full_path_rus']}\n";
}
