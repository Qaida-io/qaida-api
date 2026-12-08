"""Общее для сквозных проверок: локальная заглушка API (tools/stub_api.py) и набор вызовов, который покрывает каждую
ручку, к которой ходят инструменты. К боевому API ни одного запроса.
"""
import json
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

STUB = Path(__file__).resolve().parents[2] / "tools" / "stub_api.py"

CALLS = [
    ("parse_address", {"q": "астана кабанбай батыра 11/5"}),
    ("parse_address", {"q": "достык 89б", "extended": False, "units": False,
                       "include": "prices,apartment", "exclude": "rca"}),
    ("parse_address", {"q": "достык 8", "nationwide": True, "top_k": 10}),
    ("parse_address", {"q": "абая 10", "scope": "алматинская", "scope_level": "region"}),
    ("parse_address", {"q": "абая 10", "scope": "абай", "scope_level": "city", "include": "building_info"}),
    ("suggest_address", {"q": "алматы абылай х", "limit": 20}),
    ("suggest_address", {"q": "алматы достык 89 кв", "compact": True, "units": True, "extended": False}),
    ("suggest_address", {"q": "дост", "nationwide": True, "compact": True}),
    ("suggest_address", {"q": "абая", "scope": "алматинская", "scope_level": "region"}),
    ("lookup_address", {"q": "Z05T9X8", "exclude": "rca"}),
    ("nearby_addresses", {"lat": 51.14006, "lon": 71.4133, "limit": 20, "include": "building_info"}),
    ("parse_addresses_batch", {"addresses": ["алматы достык 89", "астана ташенова 5"],
                               "include": "prices,building_info", "exclude": "rca"}),
]


def summary(base):
    with urllib.request.urlopen(f"{base}/_stub/summary", timeout=5) as response:
        return json.load(response)


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture(scope="session")
def stub():
    port = free_port()
    # --test-hooks: ответ несет ключ запроса (_stub_key), заглушка ставит cookie, как Cloudflare, и по особым q
    # отвечает 401, 429, 502 или редиректом — см. tools/stub_api.py.
    process = subprocess.Popen([sys.executable, str(STUB), "--port", str(port), "--test-hooks"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 10
    while True:
        try:
            summary(base)
            break
        except OSError:
            if time.monotonic() > deadline:
                process.kill()
                raise
            time.sleep(0.1)
    yield base
    process.terminate()
    process.wait(timeout=10)


TOOLS = {"parse_address", "suggest_address", "lookup_address", "nearby_addresses", "parse_addresses_batch"}
