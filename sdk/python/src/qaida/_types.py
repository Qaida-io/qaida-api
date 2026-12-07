"""Значения параметров из описания API (openapi/qaida-public-v1.json); сверяются тестом."""

from __future__ import annotations

from typing import Literal

Include = Literal["region_polygon", "city_polygon", "building_polygon", "prices", "building_info", "apartment"]
Exclude = Literal[
    "hierarchy",
    "full_path_rus",
    "full_path_kaz",
    "cato",
    "rco",
    "rca",
    "postcode",
    "oldPostcode",
    "cadastre_number",
    "land_cadastre_number",
    "match",
]
ScopeLevel = Literal["region", "city"]
