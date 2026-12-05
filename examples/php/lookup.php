<?php
// Адрес по коду реестра (новый индекс, РКА, старый индекс): GET /lookup.
require __DIR__ . '/qaida.php';

$answer = qaida_call('/lookup', ['q' => 'Z05T9X8']);
echo "найдено по: {$answer['matched_by']} | зданий: {$answer['house_count']}\n";
echo $answer['results'][0]['full_path_rus'], "\n";
