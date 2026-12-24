<?php
// Минимальный клиент Qaida API на расширении curl (PHP 8+).
//
// Ключ API берется из QAIDA_API_KEY и уходит в заголовке X-Api-Key; без ключа пример печатает подсказку и ничего не вызывает.
// Ключ держите на сервере, не в коде страницы.

const BASE = 'https://api.qaida.io';

if (!getenv('QAIDA_API_KEY')) {
    fwrite(STDERR, "Задайте QAIDA_API_KEY: бесплатный ключ выдается в кабинете https://qaida.io\n");
    exit(1);
}

// GET (или POST с телом $body) на ручку $path.
// Таймаут 5 секунд. Повторяет только 429 и 503, выждав Retry-After: остальные коды при повторе вернутся теми же.
function qaida_call(string $path, array $params = [], ?array $body = null, int $retries = 3): array
{
    $base = getenv('QAIDA_API_URL') ?: BASE;
    $url = $base . $path;
    if ($params) {
        $url .= '?' . http_build_query($params); // кириллица кодируется здесь
    }
    $headers = ['X-Api-Key: ' . getenv('QAIDA_API_KEY')];
    for ($attempt = 1; ; $attempt++) {
        $retryAfter = 1;
        $curl = curl_init($url);
        curl_setopt_array($curl, [
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_TIMEOUT => 5,
            CURLOPT_HTTPHEADER => $headers,
            CURLOPT_HEADERFUNCTION => function ($curl, $line) use (&$retryAfter) {
                if (stripos($line, 'Retry-After:') === 0) {
                    $retryAfter = (int) trim(substr($line, 12));
                }
                return strlen($line);
            },
        ]);
        if ($body !== null) {
            curl_setopt($curl, CURLOPT_POST, true);
            curl_setopt($curl, CURLOPT_POSTFIELDS, json_encode($body, JSON_UNESCAPED_UNICODE));
            curl_setopt($curl, CURLOPT_HTTPHEADER, array_merge($headers, ['Content-Type: application/json']));
        }
        $text = curl_exec($curl);
        $status = curl_getinfo($curl, CURLINFO_RESPONSE_CODE);
        curl_close($curl);
        if ($status === 200) {
            return json_decode($text, true, 512, JSON_THROW_ON_ERROR);
        }
        if (in_array($status, [429, 503], true) && $attempt < $retries) {
            sleep(max(1, $retryAfter));
            continue;
        }
        throw new RuntimeException("$status: $text");
    }
}

// Адрес подтвержден до здания: match.level === 'house' и match.type !== 'partial'.
// Блок match убран параметром exclude=match — вернется null.
function qaida_confirmed(array $result): ?bool
{
    $match = $result['match'] ?? null;
    return $match === null ? null : ($match['level'] === 'house' && $match['type'] !== 'partial');
}
