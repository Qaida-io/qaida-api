<?php
// Минимальный клиент Qaida API на расширении curl (PHP 8+).
//
// QAIDA_API_KEY не задан — вызовы идут в открытое демо /demo/* (без ключа, лимит по IP, сокращенный ответ);
// задан — в боевые ручки с заголовком X-Api-Key. Ключ держите на сервере, не в коде страницы.

const BASE = 'https://api.qaida.io';

function qaida_key(): ?string
{
    $key = getenv('QAIDA_API_KEY');
    return $key === false || $key === '' ? null : $key;
}

// GET (или POST с телом $body) на ручку $path; без ключа ходит в /demo$path.
// Таймаут 5 секунд. Повторяет только 429 и 503, выждав Retry-After: остальные коды при повторе вернутся теми же.
function qaida_call(string $path, array $params = [], ?array $body = null, int $retries = 3): array
{
    $base = getenv('QAIDA_API_URL') ?: BASE;
    $url = $base . (qaida_key() ? '' : '/demo') . $path;
    if ($params) {
        $url .= '?' . http_build_query($params); // кириллица кодируется здесь
    }
    $headers = qaida_key() ? ['X-Api-Key: ' . qaida_key()] : [];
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
// В демо блока match нет — там вернется null.
function qaida_confirmed(array $result): ?bool
{
    $match = $result['match'] ?? null;
    return $match === null ? null : ($match['level'] === 'house' && $match['type'] !== 'partial');
}
