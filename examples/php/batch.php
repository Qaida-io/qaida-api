<?php
// Пакетный разбор до 100 адресов: POST /parse/batch (нужен ключ с правом на пакетную обработку).
require __DIR__ . '/qaida.php';

$answer = qaida_call('/parse/batch', [], ['addresses' => ['достык 89б', 'астана кабанбай батыра 11/5'], 'scope' => 'алматы']);
foreach ($answer['items'] as $item) {
    $best = $item['results'][0]['full_path_rus'] ?? 'не найден';
    echo "{$item['address']} → $best | scope_conflict: ", var_export($item['scope_conflict'], true), "\n";
}
