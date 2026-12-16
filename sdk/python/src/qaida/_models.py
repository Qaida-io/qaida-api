"""Ответы API как неизменяемые объекты: удобные поля сверху, полный ответ в ``raw``.

Неизвестные поля не мешают разбору и остаются в ``raw``; значения ``kind`` и ``type`` приходят строками.
Поле, закрытое по дополнительному доступу (``"*****"``), становится ``MASKED``.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any, ClassVar, Generic, TypeVar

from ._errors import QaidaError
from ._masked import MASK, MASKED, Masked, unmask
from ._ratelimit import RateLimit

Raw = dict[str, Any]
Point = tuple[float, float]
T = TypeVar("T")
N = TypeVar("N", bound="Node")


def _point(value: Any) -> Point | None:
    """[lon, lat] → (lon, lat); [null, null] or garbage → None."""
    if isinstance(value, Sequence) and len(value) == 2 and all(isinstance(v, (int, float)) for v in value):
        return float(value[0]), float(value[1])
    return None


def _json_safe(value: Any) -> Any:
    return MASK if isinstance(value, Masked) else value


# --- узлы иерархии ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Node:
    """A hierarchy node of a type this library does not know yet; everything is in ``raw``."""

    type: str
    kind: str | None
    raw: Raw = field(repr=False, compare=False)

    @staticmethod
    def from_raw(raw: Raw) -> Node:
        cls = _NODE_TYPES.get(raw.get("type", ""))
        if cls is None:
            return Node(type=str(raw.get("type")), kind=raw.get("kind"), raw=raw)
        node: Node = cls._build(raw)
        return node


@dataclass(frozen=True, slots=True)
class AdminUnit(Node):
    """Administrative unit (``type="ats"``): country, region, district, city, rural district, locality."""

    name_ru: str | None = None
    name_kz: str | None = None
    type_ru: str | None = None
    type_kz: str | None = None
    cato: int | None = None
    rco: int | None = None
    geometry: Raw | None = field(default=None, repr=False)

    @classmethod
    def _build(cls, raw: Raw) -> AdminUnit:
        return cls(
            type="ats",
            kind=raw.get("kind"),
            raw=raw,
            name_ru=raw.get("name_ru"),
            name_kz=raw.get("name_kz"),
            type_ru=raw.get("type_ru"),
            type_kz=raw.get("type_kz"),
            cato=raw.get("cato"),
            rco=raw.get("rco"),
            geometry=raw.get("geometry"),
        )


@dataclass(frozen=True, slots=True)
class GeoObject(Node):
    """Street (``kind="street"``) or area (``kind="area"``: microdistrict, housing estate, garden society)."""

    name_ru: str | None = None
    name_kz: str | None = None
    type_ru: str | None = None
    type_kz: str | None = None
    rco: int | None = None

    @classmethod
    def _build(cls, raw: Raw) -> GeoObject:
        return cls(
            type="geo",
            kind=raw.get("kind"),
            raw=raw,
            name_ru=raw.get("name_ru"),
            name_kz=raw.get("name_kz"),
            type_ru=raw.get("type_ru"),
            type_kz=raw.get("type_kz"),
            rco=raw.get("rco"),
        )


@dataclass(frozen=True, slots=True)
class Building(Node):
    """Building from the address register (``type="building"``). Fields closed by extra access are ``MASKED``."""

    number: str | None = None
    type_ru: str | None = None
    type_kz: str | None = None
    rca: int | Masked | None = None
    cadastre_number: str | Masked | None = None
    land_cadastre_number: str | Masked | None = None
    postcode: str | None = None
    old_postcode: str | None = None
    year_built: int | None = None
    floors: int | Masked | None = None
    complex_name: str | None = None
    flats_count: int | Masked | None = None
    non_residential_count: int | Masked | None = None
    geometry: Raw | None = field(default=None, repr=False)

    @classmethod
    def _build(cls, raw: Raw) -> Building:
        return cls(
            type="building",
            kind=raw.get("kind"),
            raw=raw,
            number=raw.get("number"),
            type_ru=raw.get("type_ru"),
            type_kz=raw.get("type_kz"),
            rca=unmask(raw.get("rca")),
            cadastre_number=unmask(raw.get("cadastre_number")),
            land_cadastre_number=unmask(raw.get("land_cadastre_number")),
            postcode=raw.get("postcode"),
            old_postcode=raw.get("oldPostcode"),
            year_built=unmask(raw.get("year_built")),
            floors=unmask(raw.get("floors")),
            complex_name=raw.get("complex_name"),
            flats_count=unmask(raw.get("flats_count")),
            non_residential_count=unmask(raw.get("non_residential_count")),
            geometry=raw.get("geometry"),
        )


@dataclass(frozen=True, slots=True)
class Apartment(Node):
    """Flat, room, office or other premises of the building (``type="apartment"``)."""

    number: str | None = None
    type_ru: str | None = None
    type_kz: str | None = None
    rca: int | Masked | None = None

    @classmethod
    def _build(cls, raw: Raw) -> Apartment:
        return cls(
            type="apartment",
            kind=raw.get("kind"),
            raw=raw,
            number=raw.get("number"),
            type_ru=raw.get("type_ru"),
            type_kz=raw.get("type_kz"),
            rca=unmask(raw.get("rca")),
        )


_NODE_TYPES: dict[str, Any] = {"ats": AdminUnit, "geo": GeoObject, "building": Building, "apartment": Apartment}


# --- части результата ------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Correction:
    original: str
    replacement: str
    kind: str | None = None


@dataclass(frozen=True, slots=True)
class Match:
    """How the address was found: ``level`` (``house``, ``street``, ...) and ``type`` (``exact`` ... ``partial``)."""

    level: str
    type: str
    ambiguous: bool
    unmatched: list[str]
    corrections: list[Correction]
    requested_unit: str | None = None
    locality_relation: str | None = None
    raw: Raw = field(default_factory=dict, repr=False, compare=False)

    @classmethod
    def from_raw(cls, raw: Raw) -> Match:
        return cls(
            level=raw.get("level", ""),
            type=raw.get("type", ""),
            ambiguous=bool(raw.get("ambiguous")),
            unmatched=list(raw.get("unmatched") or []),
            corrections=[
                Correction(original=c.get("original", ""), replacement=c.get("replacement", ""), kind=c.get("kind"))
                for c in raw.get("corrections") or []
            ],
            requested_unit=raw.get("requested_unit"),
            locality_relation=raw.get("locality_relation"),
            raw=raw,
        )


@dataclass(frozen=True, slots=True)
class Market:
    """Median asking prices per m², only with ``include=["prices"]``."""

    sale_m2: int | None
    rent_m2: int | None
    sale_source: str | None
    rent_source: str | None
    raw: Raw = field(default_factory=dict, repr=False, compare=False)

    @classmethod
    def from_raw(cls, raw: Raw) -> Market:
        return cls(
            sale_m2=raw.get("sale_m2"),
            rent_m2=raw.get("rent_m2"),
            sale_source=raw.get("sale_source"),
            rent_source=raw.get("rent_source"),
            raw=raw,
        )


@dataclass(frozen=True, slots=True)
class Scope:
    """The administrative unit the search was limited to (``scope``)."""

    uid: int | None
    kato: int | None
    name_ru: str | None
    name_kz: str | None
    type_ru: str | None
    type_kz: str | None
    matched_by: str | None
    raw: Raw = field(default_factory=dict, repr=False, compare=False)

    @classmethod
    def from_raw(cls, raw: Raw | None) -> Scope | None:
        if not isinstance(raw, dict):
            return None
        return cls(
            uid=raw.get("uid"),
            kato=raw.get("kato"),
            name_ru=raw.get("name_ru"),
            name_kz=raw.get("name_kz"),
            type_ru=raw.get("type_ru"),
            type_kz=raw.get("type_kz"),
            matched_by=raw.get("matched_by"),
            raw=raw,
        )


# --- адрес -----------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Address:
    """One candidate address. Levels are found by ``kind``, not by position in ``hierarchy``."""

    hierarchy: list[Node]
    full_path_ru: str | None
    full_path_kz: str | None
    point: Point | None
    match: Match | None
    market: Market | Masked | None
    raw: Raw = field(repr=False, compare=False)

    @classmethod
    def from_raw(cls, raw: Raw) -> Address:
        return cls(**cls._fields(raw))

    @staticmethod
    def _fields(raw: Raw) -> dict[str, Any]:
        market = raw.get("market")
        return {
            "hierarchy": [Node.from_raw(node) for node in raw.get("hierarchy") or [] if isinstance(node, dict)],
            "full_path_ru": raw.get("full_path_rus"),
            "full_path_kz": raw.get("full_path_kaz"),
            "point": _point(raw.get("point")),
            "match": Match.from_raw(raw["match"]) if isinstance(raw.get("match"), dict) else None,
            "market": Market.from_raw(market) if isinstance(market, dict) else unmask(market),
            "raw": raw,
        }

    # координаты
    @property
    def lon(self) -> float | None:
        return self.point[0] if self.point else None

    @property
    def lat(self) -> float | None:
        return self.point[1] if self.point else None

    @property
    def confirmed(self) -> bool | None:
        """Confirmed down to the building: ``match.level == "house"`` and ``match.type != "partial"``."""
        if self.match is None:
            return None
        return self.match.level == "house" and self.match.type != "partial"

    # уровни
    def _node(self, cls: type[N], kind: str | None = None) -> N | None:
        for node in self.hierarchy:
            if isinstance(node, cls) and (kind is None or node.kind == kind):
                return node
        return None

    @property
    def country(self) -> AdminUnit | None:
        return self._node(AdminUnit, "country")

    @property
    def region(self) -> AdminUnit | None:
        """Region, or a city of republican significance (Almaty, Astana, Shymkent) as a region."""
        return self._node(AdminUnit, "region")

    @property
    def district(self) -> AdminUnit | None:
        return self._node(AdminUnit, "district")

    @property
    def city(self) -> AdminUnit | None:
        return self._node(AdminUnit, "city")

    @property
    def rural_district(self) -> AdminUnit | None:
        """Rural district (сельский округ): an ``ats`` node with ``kind="area"``."""
        return self._node(AdminUnit, "area")

    @property
    def locality(self) -> AdminUnit | None:
        """Village or settlement."""
        return self._node(AdminUnit, "locality")

    @property
    def street(self) -> GeoObject | None:
        return self._node(GeoObject, "street")

    @property
    def area(self) -> GeoObject | None:
        """Microdistrict, housing estate or garden society: a ``geo`` node with ``kind="area"``."""
        return self._node(GeoObject, "area")

    @property
    def house(self) -> Building | None:
        return self._node(Building)

    @property
    def apartment(self) -> Apartment | None:
        return self._node(Apartment)

    # плоские поля дома
    @property
    def rca(self) -> int | Masked | None:
        """RCA (РКА) of the building."""
        return self.house.rca if self.house else None

    @property
    def cadastre_number(self) -> str | Masked | None:
        return self.house.cadastre_number if self.house else None

    @property
    def land_cadastre_number(self) -> str | Masked | None:
        return self.house.land_cadastre_number if self.house else None

    @property
    def postcode(self) -> str | None:
        return self.house.postcode if self.house else None

    @property
    def old_postcode(self) -> str | None:
        return self.house.old_postcode if self.house else None

    @property
    def year_built(self) -> int | None:
        return self.house.year_built if self.house else None

    @property
    def floors(self) -> int | Masked | None:
        return self.house.floors if self.house else None

    @property
    def flats_count(self) -> int | Masked | None:
        return self.house.flats_count if self.house else None

    @property
    def non_residential_count(self) -> int | Masked | None:
        return self.house.non_residential_count if self.house else None

    @property
    def complex_name(self) -> str | None:
        return self.house.complex_name if self.house else None

    @property
    def cato(self) -> int | None:
        """KATO of the deepest administrative unit that has one."""
        for node in reversed(self.hierarchy):
            if isinstance(node, AdminUnit) and node.cato is not None:
                return node.cato
        return None

    @property
    def rco(self) -> int | None:
        """RCO (РКО) of the deepest administrative unit or street that has one."""
        for node in reversed(self.hierarchy):
            if isinstance(node, (AdminUnit, GeoObject)) and node.rco is not None:
                return node.rco
        return None

    @property
    def sale_m2(self) -> int | Masked | None:
        return self.market.sale_m2 if isinstance(self.market, Market) else self.market

    @property
    def rent_m2(self) -> int | Masked | None:
        return self.market.rent_m2 if isinstance(self.market, Market) else self.market

    def _properties(self) -> dict[str, Any]:
        names = ("rca", "cadastre_number", "land_cadastre_number", "postcode", "old_postcode", "cato", "rco")
        properties: dict[str, Any] = {
            "full_path_ru": self.full_path_ru,
            "full_path_kz": self.full_path_kz,
            "confirmed": self.confirmed,
            "match_level": self.match.level if self.match else None,
        }
        properties.update({name: _json_safe(getattr(self, name)) for name in names})
        return properties

    def geojson_features(self) -> list[Raw]:
        """GeoJSON features: the point (if any) and the building outline (if ``include=["building_polygon"]``)."""
        features: list[Raw] = []
        if self.point:
            geometry = {"type": "Point", "coordinates": list(self.point)}
            features.append({"type": "Feature", "geometry": geometry, "properties": self._properties()})
            features[-1]["properties"]["geometry_role"] = "point"
        outline = self.house.geometry if self.house else None
        if isinstance(outline, dict) and outline.get("type"):
            properties = self._properties()
            properties["geometry_role"] = "building"
            features.append({"type": "Feature", "geometry": outline, "properties": properties})
        return features

    def to_geojson(self) -> Raw:
        return {"type": "FeatureCollection", "features": self.geojson_features()}


@dataclass(frozen=True, slots=True)
class NearbyAddress(Address):
    """A ``nearby`` result: the address plus the distance to the query point."""

    distance_m: float | None = None
    shared_point: int | None = None

    @classmethod
    def from_raw(cls, raw: Raw) -> NearbyAddress:
        return cls(**cls._fields(raw), distance_m=raw.get("distance_m"), shared_point=raw.get("shared_point"))


@dataclass(frozen=True, slots=True)
class Suggestion:
    """One suggestion while typing."""

    kind: str
    uid: int | None
    text_ru: str
    text_kz: str
    point: Point | None
    raw: Raw = field(repr=False, compare=False)

    @classmethod
    def from_raw(cls, raw: Raw) -> Suggestion:
        return cls(
            kind=raw.get("kind", ""),
            uid=raw.get("uid"),
            text_ru=raw.get("text_ru", ""),
            text_kz=raw.get("text_kz", ""),
            point=_point(raw.get("point")),
            raw=raw,
        )

    @property
    def lon(self) -> float | None:
        return self.point[0] if self.point else None

    @property
    def lat(self) -> float | None:
        return self.point[1] if self.point else None

    def geojson_features(self) -> list[Raw]:
        if not self.point:
            return []
        properties = {"kind": self.kind, "uid": self.uid, "text_ru": self.text_ru, "text_kz": self.text_kz}
        return [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": list(self.point)},
                "properties": properties,
            }
        ]


# --- ответы ----------------------------------------------------------------------------------------------------


class _Response(Generic[T]):
    """Shared by every response: the full body (``raw``), JSON output, iteration over results."""

    __slots__ = ()
    _items_name: ClassVar[str] = "results"

    @property
    def raw(self) -> Raw:
        """The full API answer, unchanged."""
        raise NotImplementedError

    def _items(self) -> list[T]:
        return getattr(self, self._items_name)  # type: ignore[no-any-return]

    def __iter__(self) -> Iterator[T]:
        return iter(self._items())

    def __len__(self) -> int:
        return len(self._items())

    @property
    def best(self) -> T | None:
        """The first (best) item, or None when there is none."""
        items = self._items()
        return items[0] if items else None

    def to_dict(self) -> Raw:
        """The full API answer as a dict (the same object as ``raw``)."""
        return self.raw

    def to_json(self, indent: int | None = None) -> str:
        """The full API answer as JSON; Cyrillic is kept as is."""
        return json.dumps(self.raw, ensure_ascii=False, indent=indent)

    def pretty(self) -> str:
        """The full API answer as indented JSON, for reading."""
        return self.to_json(indent=2)

    def __str__(self) -> str:
        return self.pretty()

    def to_geojson(self) -> Raw:
        """A GeoJSON FeatureCollection of every item with a point (and building outlines, if requested)."""
        features = [feature for item in self._addresses() for feature in item.geojson_features()]
        return {"type": "FeatureCollection", "features": features}

    def _addresses(self) -> list[Any]:
        return self._items()

    def __repr__(self) -> str:
        query = getattr(self, "query", None)
        head = f"query={query!r}, " if isinstance(query, str) else ""
        return f"{type(self).__name__}({head}{self._items_name}={len(self)})"


@dataclass(frozen=True, slots=True, repr=False)
class ParseResponse(_Response[Address]):
    """Answer of ``parse``: candidates, the best first."""

    query: str
    results: list[Address]
    scope: Scope | None
    scope_conflict: bool | None
    search: Raw | None
    raw: Raw = field(compare=False)
    request_id: str | None = field(default=None, compare=False)
    rate_limit: RateLimit | None = field(default=None, compare=False)

    @classmethod
    def from_raw(cls, raw: Raw, *, request_id: str | None = None, rate_limit: RateLimit | None = None) -> ParseResponse:
        return cls(
            query=raw.get("query", ""),
            results=[Address.from_raw(r) for r in raw.get("results") or []],
            scope=Scope.from_raw(raw.get("scope")),
            scope_conflict=raw.get("scope_conflict"),
            search=raw.get("search"),
            raw=raw,
            request_id=request_id,
            rate_limit=rate_limit,
        )


@dataclass(frozen=True, slots=True, repr=False)
class SuggestResponse(_Response[Suggestion]):
    """Answer of ``suggest``."""

    _items_name: ClassVar[str] = "suggestions"
    query: str
    suggestions: list[Suggestion]
    scope: Scope | None
    search: Raw | None
    raw: Raw = field(compare=False)
    request_id: str | None = field(default=None, compare=False)
    rate_limit: RateLimit | None = field(default=None, compare=False)

    @classmethod
    def from_raw(
        cls, raw: Raw, *, request_id: str | None = None, rate_limit: RateLimit | None = None
    ) -> SuggestResponse:
        return cls(
            query=raw.get("query", ""),
            suggestions=[Suggestion.from_raw(s) for s in raw.get("suggestions") or []],
            scope=Scope.from_raw(raw.get("scope")),
            search=raw.get("search"),
            raw=raw,
            request_id=request_id,
            rate_limit=rate_limit,
        )


@dataclass(frozen=True, slots=True)
class Complex:
    """The residential complex a ``lookup`` by name found (``complex``); ``adverts``: its sale and rental listings."""

    name: str | None
    city: str | None
    region: str | None
    adverts: int | None
    raw: Raw = field(default_factory=dict, repr=False, compare=False)

    @classmethod
    def from_raw(cls, raw: Raw | None) -> Complex | None:
        if not isinstance(raw, dict):
            return None
        return cls(
            name=raw.get("name"),
            city=raw.get("city"),
            region=raw.get("region"),
            adverts=raw.get("adverts"),
            raw=raw,
        )


@dataclass(frozen=True, slots=True, repr=False)
class LookupResponse(_Response[Address]):
    """Answer of ``lookup``: buildings with the code or of the residential complex named in the query.

    ``matched_by`` is postcode, rca, old_postcode or complex; ``complex`` is set only for a complex name, up to 5
    buildings of it are in ``results`` and ``house_count`` counts all its buildings linked to the register.
    """

    query: str
    matched_by: str | None
    house_count: int | None
    results: list[Address]
    complex: Complex | None
    raw: Raw = field(compare=False)
    request_id: str | None = field(default=None, compare=False)
    rate_limit: RateLimit | None = field(default=None, compare=False)

    @classmethod
    def from_raw(
        cls, raw: Raw, *, request_id: str | None = None, rate_limit: RateLimit | None = None
    ) -> LookupResponse:
        return cls(
            query=raw.get("query", ""),
            matched_by=raw.get("matched_by"),
            house_count=raw.get("house_count"),
            results=[Address.from_raw(r) for r in raw.get("results") or []],
            complex=Complex.from_raw(raw.get("complex")),
            raw=raw,
            request_id=request_id,
            rate_limit=rate_limit,
        )


@dataclass(frozen=True, slots=True, repr=False)
class NearbyResponse(_Response[NearbyAddress]):
    """Answer of ``nearby``: buildings around the point, the nearest first."""

    lat: float | None
    lon: float | None
    results: list[NearbyAddress]
    raw: Raw = field(compare=False)
    request_id: str | None = field(default=None, compare=False)
    rate_limit: RateLimit | None = field(default=None, compare=False)

    @classmethod
    def from_raw(
        cls, raw: Raw, *, request_id: str | None = None, rate_limit: RateLimit | None = None
    ) -> NearbyResponse:
        query = raw.get("query")
        if not isinstance(query, dict):
            query = {}
        return cls(
            lat=query.get("lat"),
            lon=query.get("lon"),
            results=[NearbyAddress.from_raw(r) for r in raw.get("results") or []],
            raw=raw,
            request_id=request_id,
            rate_limit=rate_limit,
        )


@dataclass(frozen=True, slots=True)
class BatchItem:
    """One address of a batch: its candidates, or the error that kept it from being parsed."""

    address: str
    results: list[Address]
    scope_conflict: bool | None
    error: QaidaError | None = None
    raw: Raw = field(default_factory=dict, repr=False, compare=False)

    @classmethod
    def from_raw(cls, raw: Raw) -> BatchItem:
        return cls(
            address=raw.get("address", ""),
            results=[Address.from_raw(r) for r in raw.get("results") or []],
            scope_conflict=raw.get("scope_conflict"),
            raw=raw,
        )

    @classmethod
    def failed(cls, address: str, error: QaidaError) -> BatchItem:
        raw: Raw = {"address": address, "results": [], "scope_conflict": None, "error": str(error)}
        return cls(address=address, results=[], scope_conflict=None, error=error, raw=raw)

    @property
    def best(self) -> Address | None:
        return self.results[0] if self.results else None


@dataclass(frozen=True, slots=True, repr=False)
class BatchResponse(_Response[BatchItem]):
    """Answer of ``parse_batch``: one item per address, in the same order."""

    _items_name: ClassVar[str] = "items"
    count: int
    items: list[BatchItem]
    scope: Scope | None
    raw: Raw = field(compare=False)
    request_id: str | None = field(default=None, compare=False)
    rate_limit: RateLimit | None = field(default=None, compare=False)

    @classmethod
    def from_raw(cls, raw: Raw, *, request_id: str | None = None, rate_limit: RateLimit | None = None) -> BatchResponse:
        items = [BatchItem.from_raw(i) for i in raw.get("items") or []]
        return cls(
            count=raw.get("count", len(items)),
            items=items,
            scope=Scope.from_raw(raw.get("scope")),
            raw=raw,
            request_id=request_id,
            rate_limit=rate_limit,
        )

    def _addresses(self) -> list[Any]:
        return [address for item in self.items for address in item.results]


@dataclass(frozen=True, slots=True, repr=False)
class BatchResult(_Response[BatchItem]):
    """Result of ``parse_many``: one item per input address, in order.

    ``complete`` is False when the run stopped early (``error`` says why); items that were not parsed carry that error.
    """

    _items_name: ClassVar[str] = "items"
    items: list[BatchItem]
    complete: bool
    error: QaidaError | None = None
    scope: Scope | None = None
    request_id: str | None = field(default=None, compare=False)
    rate_limit: RateLimit | None = field(default=None, compare=False)

    @property
    def raw(self) -> Raw:
        """The items in the shape of the ``/parse/batch`` answer; unparsed items get an ``error`` string."""
        return {
            "count": len(self.items),
            "items": [item.raw for item in self.items],
            "scope": self.scope.raw if self.scope else None,
        }

    def _addresses(self) -> list[Any]:
        return [address for item in self.items for address in item.results]

    def __repr__(self) -> str:
        return f"BatchResult(items={len(self.items)}, complete={self.complete})"


__all__ = [
    "MASKED",
    "Address",
    "AdminUnit",
    "Apartment",
    "BatchItem",
    "BatchResponse",
    "BatchResult",
    "Building",
    "Correction",
    "GeoObject",
    "LookupResponse",
    "Market",
    "Match",
    "NearbyAddress",
    "NearbyResponse",
    "Node",
    "ParseResponse",
    "Scope",
    "SuggestResponse",
    "Suggestion",
]
