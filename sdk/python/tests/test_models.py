"""Модели ответов на примерах из описания API и на ручных вариантах этих примеров."""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from typing import Any

import pytest

from qaida import MASKED, QaidaError, RateLimit
from qaida._models import (
    Address,
    AdminUnit,
    Apartment,
    BatchItem,
    BatchResponse,
    BatchResult,
    Building,
    Complex,
    GeoObject,
    LookupResponse,
    Market,
    NearbyAddress,
    NearbyResponse,
    Node,
    ParseResponse,
    Suggestion,
    SuggestResponse,
)

Example = Callable[[str], dict[str, Any]]


def first(raw: dict[str, Any]) -> dict[str, Any]:
    return raw["results"][0]  # type: ignore[no-any-return]


def test_parse_example_fields(example: Example) -> None:
    r = ParseResponse.from_raw(example("/parse"))
    assert r.query == "астана кабанбай батыра 11/5"
    assert len(r) == 1
    best = r.best
    assert isinstance(best, Address)
    assert isinstance(best.city, AdminUnit) and best.city.name_ru == "Астана"
    assert isinstance(best.region, AdminUnit) and best.region.kind == "region"
    assert best.country is not None and best.country.name_ru == "Казахстан"
    assert isinstance(best.street, GeoObject) and best.street.name_ru == "Қабанбай Батыр"
    assert best.street.type_ru == "Проспект"
    assert isinstance(best.house, Building) and best.house.number == "11/5"
    assert best.point == (71.41329956054688, 51.14006042480469)
    assert best.lat == pytest.approx(51.14006)
    assert best.lon == pytest.approx(71.4133)
    assert best.confirmed is True
    assert best.match is not None and best.match.type == "alias" and best.match.corrections == []
    assert best.district is None and best.locality is None and best.apartment is None


def test_flat_fields_from_house_and_cato_rco(example: Example) -> None:
    best = ParseResponse.from_raw(example("/parse")).best
    assert best is not None
    assert best.rca == 202100297954282
    assert best.postcode == "Z05T9X8"
    assert best.old_postcode == "010000"
    assert best.cadastre_number is MASKED
    assert best.land_cadastre_number is None
    assert best.cato == 710000000
    assert best.rco == 4000000237184
    assert best.year_built is None and best.floors is None and best.market is None and best.sale_m2 is None
    assert best.full_path_ru.startswith("Республика Казахстан")
    assert best.full_path_kz.startswith("Қазақстан")


def test_masked_fields_become_MASKED(example: Example) -> None:
    raw = example("/parse")
    first(raw)["hierarchy"][-1].update(floors="*****", flats_count="*****", year_built=2015)
    first(raw)["market"] = "*****"
    best = ParseResponse.from_raw(raw).best
    assert best is not None
    assert best.floors is MASKED and best.flats_count is MASKED
    assert best.year_built == 2015
    assert best.market is MASKED and best.sale_m2 is MASKED and best.rent_m2 is MASKED


def test_market_open(example: Example) -> None:
    raw = example("/parse")
    first(raw)["market"] = {"sale_m2": 512000, "rent_m2": 4100, "sale_source": "building", "rent_source": "complex"}
    best = ParseResponse.from_raw(raw).best
    assert best is not None
    assert best.market == Market(sale_m2=512000, rent_m2=4100, sale_source="building", rent_source="complex", raw={})
    assert best.sale_m2 == 512000 and best.rent_m2 == 4100


def test_null_point(example: Example) -> None:
    raw = example("/parse")
    first(raw)["point"] = [None, None]
    r = ParseResponse.from_raw(raw)
    assert r.best is not None
    assert r.best.point is None and r.best.lat is None and r.best.lon is None
    assert r.to_geojson() == {"type": "FeatureCollection", "features": []}


def test_no_hierarchy_no_match(example: Example) -> None:
    raw = example("/parse")
    del first(raw)["hierarchy"], first(raw)["match"]
    best = ParseResponse.from_raw(raw).best
    assert best is not None
    assert best.hierarchy == []
    assert best.city is None and best.house is None and best.street is None
    assert best.rca is None and best.cato is None and best.rco is None and best.postcode is None
    assert best.match is None and best.confirmed is None


@pytest.mark.parametrize(("level", "kind", "confirmed"), [("house", "partial", False), ("street", "exact", False)])
def test_not_confirmed(example: Example, level: str, kind: str, confirmed: bool) -> None:
    raw = example("/parse")
    first(raw)["match"].update(level=level, type=kind)
    best = ParseResponse.from_raw(raw).best
    assert best is not None and best.confirmed is confirmed


def test_rural_district_vs_area(example: Example) -> None:
    raw = example("/parse")
    hierarchy = first(raw)["hierarchy"]
    rural = {"type": "ats", "kind": "area", "name_ru": "Округ", "name_kz": "Округ", "type_ru": "", "type_kz": ""}
    micro = {"type": "geo", "kind": "area", "name_ru": "Самал-2", "name_kz": "Самал-2", "type_ru": "", "type_kz": ""}
    hierarchy[3:3] = [rural, micro]
    best = ParseResponse.from_raw(raw).best
    assert best is not None
    assert isinstance(best.rural_district, AdminUnit) and best.rural_district.name_ru == "Округ"
    assert isinstance(best.area, GeoObject) and best.area.name_ru == "Самал-2"


def test_unknown_node_type_kept_as_Node(example: Example) -> None:
    raw = example("/parse")
    first(raw)["hierarchy"].append({"type": "parcel", "kind": "plot", "id": 7})
    best = ParseResponse.from_raw(raw).best
    assert best is not None
    node = best.hierarchy[-1]
    assert type(node) is Node and node.type == "parcel" and node.raw["id"] == 7


def test_apartment_node(example: Example) -> None:
    raw = example("/parse")
    flat = {"type": "apartment", "kind": "flat", "number": "12", "rca": "*****", "type_ru": "Квартира", "type_kz": ""}
    first(raw)["hierarchy"].append(flat)
    best = ParseResponse.from_raw(raw).best
    assert best is not None
    assert isinstance(best.apartment, Apartment)
    assert best.apartment.number == "12" and best.apartment.rca is MASKED
    assert best.rca == 202100297954282  # РКА здания, не квартиры


def test_pretty_keeps_cyrillic_and_equals_raw(example: Example) -> None:
    raw = example("/parse")
    original = copy.deepcopy(raw)
    r = ParseResponse.from_raw(raw)
    assert r.raw == original and r.to_dict() == original
    assert json.loads(r.to_json()) == original
    assert r.pretty() == json.dumps(original, ensure_ascii=False, indent=2)
    assert "Астана" in r.pretty() and "\\u04" not in r.pretty()
    assert str(r) == r.pretty()
    assert repr(r) == "ParseResponse(query='астана кабанбай батыра 11/5', results=1)"
    assert raw == original  # модели не меняют входной dict


def test_geojson_points_and_building_polygon(example: Example) -> None:
    raw = example("/parse")
    polygon = {"type": "Polygon", "coordinates": [[[71.41, 51.14], [71.42, 51.14], [71.42, 51.15], [71.41, 51.14]]]}
    first(raw)["hierarchy"][-1]["geometry"] = polygon
    collection = ParseResponse.from_raw(raw).to_geojson()
    json.dumps(collection)  # без MASKED и прочих не-JSON значений
    point, building = collection["features"]
    assert point["geometry"] == {"type": "Point", "coordinates": [71.41329956054688, 51.14006042480469]}
    assert point["properties"]["geometry_role"] == "point"
    assert point["properties"]["rca"] == 202100297954282
    assert point["properties"]["cadastre_number"] == "*****"
    assert point["properties"]["confirmed"] is True
    assert point["properties"]["full_path_ru"].endswith("здание 11/5")
    assert building["geometry"] == polygon and building["properties"]["geometry_role"] == "building"


def test_suggest_example(example: Example) -> None:
    r = SuggestResponse.from_raw(example("/suggest"))
    assert len(r) == 3
    s = r.suggestions[0]
    assert isinstance(s, Suggestion) and s.kind == "street" and s.uid == 156094
    assert s.text_ru.endswith("проспект Абылай хана")
    assert s.point is None and s.lat is None
    assert [x.uid for x in r] == [156094, 71334, 8725]
    assert r.best is s
    assert repr(r) == "SuggestResponse(query='алматы абылай х', suggestions=3)"


def test_lookup_example(example: Example) -> None:
    r = LookupResponse.from_raw(example("/lookup"))
    assert r.matched_by == "postcode" and r.house_count == 1
    assert r.best is not None and r.best.rca == 202100297954282


def test_lookup_by_code_has_no_complex(example: Example) -> None:
    assert LookupResponse.from_raw(example("/lookup")).complex is None


def test_lookup_by_complex_name(example: Example) -> None:
    raw = dict(
        example("/lookup"),
        query="ЖК Хан Тенгри",
        matched_by="complex",
        house_count=34,
        complex={"name": "Хан Тенгри", "city": "Алматы", "region": "Алматы", "adverts": 137},
    )
    r = LookupResponse.from_raw(raw)
    assert r.matched_by == "complex" and r.house_count == 34
    assert r.complex == Complex(name="Хан Тенгри", city="Алматы", region="Алматы", adverts=137)
    assert r.complex is not None and r.complex.raw is raw["complex"]
    assert r.best is not None


def test_complex_tolerates_missing_and_garbage_fields() -> None:
    assert Complex.from_raw(None) is None and Complex.from_raw("x") is None  # type: ignore[arg-type]
    c = Complex.from_raw({"name": "Бастау", "extra": 1})
    assert c is not None and c.name == "Бастау" and c.city is None and c.adverts is None and c.raw["extra"] == 1


def test_nearby_example(example: Example) -> None:
    r = NearbyResponse.from_raw(example("/nearby"))
    assert r.lat == pytest.approx(51.14006) and r.lon == pytest.approx(71.4133)
    best = r.best
    assert isinstance(best, NearbyAddress)
    assert best.distance_m == 0.0 and best.shared_point == 1
    assert best.match is None and best.confirmed is None
    assert best.house is not None and best.house.number == "11/5"


def test_batch_response(example: Example) -> None:
    result = first(example("/parse"))
    raw = {
        "count": 2,
        "items": [
            {"address": "астана кабанбай батыра 11/5", "results": [result], "scope_conflict": None},
            {"address": "абракадабра", "results": [], "scope_conflict": None},
        ],
        "scope": {"uid": 1, "kato": 710000000, "name_ru": "Астана", "name_kz": "Астана", "matched_by": "name"},
    }
    r = BatchResponse.from_raw(raw)
    assert r.count == 2 and len(r) == 2
    assert r.scope is not None and r.scope.kato == 710000000 and r.scope.matched_by == "name"
    found, missing = r
    assert isinstance(found, BatchItem) and found.best is not None and found.best.rca == 202100297954282
    assert missing.best is None and missing.error is None
    assert r.raw == raw


def test_batch_result_raw_and_error_items(example: Example) -> None:
    result = first(example("/parse"))
    ok = BatchItem.from_raw({"address": "a", "results": [result], "scope_conflict": None})
    failed = BatchItem.failed("b", QaidaError("stopped"))
    batch = BatchResult(items=[ok, failed], complete=False, error=QaidaError("stopped"))
    assert len(batch) == 2 and batch.best is ok
    assert batch.raw["count"] == 2
    assert batch.raw["items"][0] == {"address": "a", "results": [result], "scope_conflict": None}
    assert batch.raw["items"][1] == {"address": "b", "results": [], "scope_conflict": None, "error": "stopped"}
    assert len(batch.to_geojson()["features"]) == 1
    assert repr(batch) == "BatchResult(items=2, complete=False)"


def test_scope_search_and_meta(example: Example) -> None:
    raw = example("/parse")
    raw["scope"] = {"uid": 1, "kato": 750000000, "name_ru": "Алматы", "name_kz": "Алматы", "matched_by": "name"}
    raw["scope_conflict"] = True
    raw["search"] = {"mode": "streets", "role": "filled", "complete": True}
    limit = RateLimit(policy="parse-day", remaining=5, reset_s=10, quota=200, window_s=86400)
    r = ParseResponse.from_raw(raw, request_id="req-9", rate_limit=limit)
    assert r.scope is not None and r.scope.name_ru == "Алматы" and r.scope.type_ru is None
    assert r.scope_conflict is True
    assert r.search == {"mode": "streets", "role": "filled", "complete": True}
    assert r.request_id == "req-9" and r.rate_limit is limit


def test_unknown_fields_are_ignored(example: Example) -> None:
    raw = example("/parse")
    raw["brand_new"] = 1
    first(raw)["also_new"] = {"x": 1}
    first(raw)["hierarchy"][-1]["new_field"] = "y"
    best = ParseResponse.from_raw(raw).best
    assert best is not None and best.house is not None and best.house.raw["new_field"] == "y"
