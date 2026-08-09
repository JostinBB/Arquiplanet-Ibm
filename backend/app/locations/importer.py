import csv
from dataclasses import dataclass
from datetime import UTC, date, datetime
from hashlib import sha256
from pathlib import Path
import unicodedata
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.locations.models import (
    Canton,
    Country,
    LocationCatalogRelease,
    Parish,
    Province,
)


CATALOG_PATH = Path(__file__).with_name("data") / "dpa_2026.csv"
CATALOG_SOURCE_NAME = "INEC - Clasificador Geográfico Estadístico 2026"
CATALOG_VERSION = "DPA-2026"
CATALOG_EFFECTIVE_DATE = date(2025, 12, 31)
CATALOG_SOURCE_URL = (
    "https://aplicaciones2.ecuadorencifras.gob.ec/SIN/descargas/cge2026.pdf"
)
PARISH_TYPES = {"urban", "rural", "unspecified"}


@dataclass(frozen=True)
class LocationRow:
    country_code: str
    country_name: str
    province_code: str
    province_name: str
    canton_code: str
    canton_name: str
    parish_code: str
    parish_name: str
    parish_type: str
    is_active: bool


def normalize_search(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    return " ".join(
        "".join(character for character in decomposed if not unicodedata.combining(character))
        .casefold()
        .split()
    )


def _stable_id(level: str, official_code: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"arquiplanet:location:{level}:{official_code}")


def _load_rows(path: Path) -> tuple[list[LocationRow], str]:
    payload = path.read_bytes()
    rows: list[LocationRow] = []
    with path.open(encoding="utf-8", newline="") as stream:
        for number, raw in enumerate(csv.DictReader(stream), start=2):
            row = LocationRow(
                country_code=raw["country_code"].strip().upper(),
                country_name=raw["country_name"].strip(),
                province_code=raw["province_code"].strip(),
                province_name=raw["province_name"].strip(),
                canton_code=raw["canton_code"].strip(),
                canton_name=raw["canton_name"].strip(),
                parish_code=raw["parish_code"].strip(),
                parish_name=raw["parish_name"].strip(),
                parish_type=raw["parish_type"].strip().lower(),
                is_active=raw["is_active"].strip().lower() == "true",
            )
            if row.country_code != "EC":
                raise ValueError(f"Fila {number}: país no soportado")
            if not (
                len(row.province_code) == 2
                and len(row.canton_code) == 4
                and len(row.parish_code) == 6
                and row.canton_code.startswith(row.province_code)
                and row.parish_code.startswith(row.canton_code)
                and row.province_code.isdigit()
                and row.canton_code.isdigit()
                and row.parish_code.isdigit()
            ):
                raise ValueError(f"Fila {number}: jerarquía DPA inválida")
            if row.parish_type not in PARISH_TYPES:
                raise ValueError(f"Fila {number}: tipo de parroquia inválido")
            rows.append(row)
    if not rows:
        raise ValueError("El catálogo territorial está vacío")
    return rows, sha256(payload).hexdigest()


def import_location_catalog(
    session: Session,
    *,
    path: Path = CATALOG_PATH,
) -> LocationCatalogRelease:
    rows, checksum = _load_rows(path)
    existing_release = session.scalar(
        select(LocationCatalogRelease).where(
            LocationCatalogRelease.checksum == checksum
        )
    )
    if existing_release is not None:
        return existing_release
    version_conflict = session.scalar(
        select(LocationCatalogRelease).where(
            LocationCatalogRelease.version == CATALOG_VERSION
        )
    )
    if version_conflict is not None:
        raise ValueError("La versión DPA-2026 ya existe con otro checksum")

    release = LocationCatalogRelease(
        id=_stable_id("release", f"{CATALOG_VERSION}:{checksum}"),
        source_name=CATALOG_SOURCE_NAME,
        version=CATALOG_VERSION,
        effective_date=CATALOG_EFFECTIVE_DATE,
        source_url=CATALOG_SOURCE_URL,
        checksum=checksum,
        imported_at=datetime.now(UTC),
    )
    session.add(release)

    countries = list(session.scalars(select(Country)).all())
    provinces = list(session.scalars(select(Province)).all())
    cantons = list(session.scalars(select(Canton)).all())
    parishes = list(session.scalars(select(Parish)).all())
    country_by_code = {item.official_code: item for item in countries if item.official_code}
    country_by_iso = {item.iso_code: item for item in countries}
    province_by_code = {item.official_code: item for item in provinces if item.official_code}
    province_by_name = {
        (item.country_id, normalize_search(item.name)): item
        for item in provinces
        if item.official_code is None
    }
    canton_by_code = {item.official_code: item for item in cantons if item.official_code}
    canton_by_name = {
        (item.province_id, normalize_search(item.name)): item
        for item in cantons
        if item.official_code is None
    }
    parish_by_code = {item.official_code: item for item in parishes if item.official_code}
    parish_by_name = {
        (item.canton_id, normalize_search(item.name)): item
        for item in parishes
        if item.official_code is None
    }
    active_provinces: set[str] = set()
    active_cantons: set[str] = set()
    active_parishes: set[str] = set()

    with session.no_autoflush:
        for row in rows:
            country = country_by_code.get(row.country_code) or country_by_iso.get(
                row.country_code
            )
            if country is None:
                country = Country(
                    id=_stable_id("country", row.country_code),
                    iso_code=row.country_code,
                    name=row.country_name,
                    official_code=row.country_code,
                    search_name=normalize_search(row.country_name),
                )
                session.add(country)
                country_by_iso[row.country_code] = country
            country.name = row.country_name
            country.official_code = row.country_code
            country.source_release_id = release.id
            country.search_name = normalize_search(row.country_name)
            country.is_active = True
            country_by_code[row.country_code] = country

            province = province_by_code.get(row.province_code) or province_by_name.pop(
                (country.id, normalize_search(row.province_name)), None
            )
            if province is None:
                province = Province(
                    id=_stable_id("province", row.province_code),
                    country_id=country.id,
                    name=row.province_name,
                    official_code=row.province_code,
                    search_name=normalize_search(row.province_name),
                )
                session.add(province)
            province.country_id = country.id
            province.name = row.province_name
            province.official_code = row.province_code
            province.source_release_id = release.id
            province.search_name = normalize_search(row.province_name)
            province.is_active = True
            province_by_code[row.province_code] = province
            active_provinces.add(row.province_code)

            canton = canton_by_code.get(row.canton_code) or canton_by_name.pop(
                (province.id, normalize_search(row.canton_name)), None
            )
            if canton is None:
                canton = Canton(
                    id=_stable_id("canton", row.canton_code),
                    province_id=province.id,
                    name=row.canton_name,
                    official_code=row.canton_code,
                    search_name=normalize_search(row.canton_name),
                )
                session.add(canton)
            canton.province_id = province.id
            canton.name = row.canton_name
            canton.official_code = row.canton_code
            canton.source_release_id = release.id
            canton.search_name = normalize_search(row.canton_name)
            canton.is_active = True
            canton_by_code[row.canton_code] = canton
            active_cantons.add(row.canton_code)

            parish = parish_by_code.get(row.parish_code) or parish_by_name.pop(
                (canton.id, normalize_search(row.parish_name)), None
            )
            if parish is None:
                parish = Parish(
                    id=_stable_id("parish", row.parish_code),
                    canton_id=canton.id,
                    name=row.parish_name,
                    official_code=row.parish_code,
                )
                session.add(parish)
            parish.canton_id = canton.id
            parish.name = row.parish_name
            parish.official_code = row.parish_code
            parish.source_release_id = release.id
            parish.search_name = normalize_search(
                f"{row.parish_name} {row.canton_name} {row.province_name} {row.country_name}"
            )
            parish.parish_type = row.parish_type
            parish.is_active = row.is_active
            parish_by_code[row.parish_code] = parish
            if row.is_active:
                active_parishes.add(row.parish_code)

    for item in provinces:
        if item.official_code and item.official_code not in active_provinces:
            item.is_active = False
    for item in cantons:
        if item.official_code and item.official_code not in active_cantons:
            item.is_active = False
    for item in parishes:
        if item.official_code and item.official_code not in active_parishes:
            item.is_active = False
    session.flush()
    return release
