<?php
// Паспорт объекта недвижимости по РКА или адресу: GET /report (без ключа — /demo/report).
require __DIR__ . '/qaida.php';

// Адрес дома; чтобы получить квартиру, добавьте ее номер: «..., кв. 45».
$answer = qaida_call('/report', ['q' => 'астана проспект туран 46а']);
$match = $answer['match'] ?? null;                  // у запроса по РКА блока match нет
$confirmed = $match === null
    || ($match['level'] === 'house' && !in_array($match['type'], ['partial', 'ambiguous'], true) && !$match['ambiguous']);
echo $answer['object']['address_ru'], $confirmed ? '' : ' (проверьте адрес: совпадение неточное)', "\n";
echo "объект: {$answer['object_status']} | год постройки: {$answer['building']['year_built']} | этажей: {$answer['building']['floors']}\n";

// building_only — найдено только здание: записи его квартир не считаются, число сделок равно 0.
if ($answer['object_status'] === 'found') {
    $deals = $answer['deals'];
    echo "сделок: {$deals['count']} | первая: {$deals['first_date']} | последняя: {$deals['last_date']}\n";
}

// Поле по дополнительному доступу приходит строкой '*****'; null — сделок для медианы мало.
foreach (['дом' => 'building', 'район' => 'kato', 'регион' => 'region'] as $title => $level) {
    $price = $answer['prices'][$level];
    if ($price === '*****') {
        echo "медиана цены за м², $title: по дополнительному доступу\n";
    } elseif (($price['median_m2'] ?? null) === null) {
        echo "медиана цены за м², $title: нет данных\n";
    } else {
        echo "медиана цены за м², $title: {$price['median_m2']} | сделок: {$price['n']}\n";
    }
}
