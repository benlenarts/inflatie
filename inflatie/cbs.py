"""CBS OData API abstractie voor CPI-data.

Haalt consumentenprijsindex (CPI) data op via de CBS OData API.
Twee tabellen worden gebruikt:
  - 83131NED: CPI met basisjaar 2015=100 (beschikbaar 1996 t/m dec 2025)
  - 86141NED: CPI met basisjaar 2025=100 (beschikbaar vanaf jan 2025)

Bij perioden die beide tabellen beslaan worden de reeksen aaneengeketend
via de overlappende maand december 2025.
"""

from dataclasses import dataclass

import cbsodata

# CBS tabelcodes voor CPI-data
TABLE_OLD = "83131NED"  # 2015=100, t/m dec 2025
TABLE_NEW = "86141NED"  # 2025=100, vanaf jan 2025

# Grensmaand: vanaf hier heeft alleen de nieuwe tabel data
CUTOFF = "2026-01"

# Overlappend jaar: heel 2025 zit in beide tabellen. We gebruiken het
# volledige jaar om een stabielere herschaalfactor te berekenen (de ratio
# tussen de twee tabellen varieert per maand door herweging van het mandje).
OVERLAP_START = "2025-01"
OVERLAP_END = "2025-12"

# Nederlandse maandnamen zoals CBS ze teruggeeft in het Perioden-veld
_MONTH_NAMES = {
    "januari": "01",
    "februari": "02",
    "maart": "03",
    "april": "04",
    "mei": "05",
    "juni": "06",
    "juli": "07",
    "augustus": "08",
    "september": "09",
    "oktober": "10",
    "november": "11",
    "december": "12",
}

# Omgekeerde mapping voor weergave
_MONTH_NUMBERS = {v: k for k, v in _MONTH_NAMES.items()}


@dataclass
class CPIRecord:
    """Eén CPI-meetpunt: een maand met bijbehorend indexcijfer."""

    period: str  # "YYYY-MM" formaat
    cpi: float


def _cbs_period(yyyy_mm: str) -> str:
    """Converteer 'YYYY-MM' naar CBS OData-formaat 'YYYYMM##'.

    CBS gebruikt het formaat '2024MM01' voor maandcijfers.
    """
    year, month = yyyy_mm.split("-")
    return f"{year}MM{month}"


def _parse_cbs_period(cbs_period: str) -> str:
    """Converteer CBS-periodeweergave '2024 januari' naar 'YYYY-MM'.

    De CBS API retourneert perioden als 'YYYY maandnaam' in het Nederlands.
    """
    parts = cbs_period.strip().split()
    year = parts[0]
    month = _MONTH_NAMES[parts[1].lower()]
    return f"{year}-{month}"


def _fetch_table(table_id: str, start: str, end: str) -> list[CPIRecord]:
    """Haal CPI-records op uit een specifieke CBS-tabel.

    Filtert op 'Alle bestedingen' (dimensie-key T001112) en de opgegeven
    periode. De CBS OData API ondersteunt ge/le op perioden niet betrouwbaar,
    dus filteren we het exacte bereik client-side.

    Args:
        table_id: CBS-tabelcode (bijv. '83131NED')
        start: Startperiode in 'YYYY-MM' formaat
        end: Eindperiode in 'YYYY-MM' formaat

    Returns:
        Lijst van CPIRecord's, gesorteerd op periode.
    """
    # 'T001112  ' is de dimensie-key voor 'Alle bestedingen' (totaal CPI).
    # Trailing spaties zijn vereist — zo staat de key in de CBS-metadata.
    odata_filter = "Bestedingscategorieen eq 'T001112  '"

    data = cbsodata.get_data(
        table_id,
        select=["Perioden", "CPI_1"],
        filters=odata_filter,
    )

    records = []
    for row in data:
        cpi_value = row.get("CPI_1")
        period_str = row.get("Perioden", "")

        # Sla rijen over zonder CPI-waarde (kan voorkomen bij nog niet
        # gepubliceerde maanden)
        if cpi_value is None:
            continue

        # Filter jaarcijfers eruit — we willen alleen maandcijfers.
        # Jaarcijfers bevatten geen maandnaam (bijv. "2024" i.p.v. "2024 januari").
        if not any(m in period_str.lower() for m in _MONTH_NAMES):
            continue

        period = _parse_cbs_period(period_str)

        # Client-side filter op het gewenste bereik, omdat de CBS OData API
        # ge/le op Perioden niet correct afhandelt (retourneert extra maanden).
        if period < start or period > end:
            continue

        records.append(CPIRecord(period=period, cpi=float(cpi_value)))

    # Sorteer op periode (lexicografisch werkt voor YYYY-MM formaat)
    records.sort(key=lambda r: r.period)
    return records


def fetch_cpi(start: str, end: str) -> list[CPIRecord]:
    """Haal CPI-indexcijfers op voor een periode, eventueel over twee tabellen.

    Handelt automatisch de overgang af tussen de oude tabel (2015=100)
    en de nieuwe tabel (2025=100). Bij cross-dataset perioden worden de
    reeksen aaneengeketend door de nieuwe reeks te herschalen naar het
    basisjaar van de oude, via de overlappende maand december 2025.

    Args:
        start: Startperiode in 'YYYY-MM' formaat (bijv. '2020-01')
        end: Eindperiode in 'YYYY-MM' formaat (bijv. '2024-06')

    Returns:
        Lijst van CPIRecord's met een consistente CPI-reeks.
    """
    # Bepaal welke tabel(len) we nodig hebben op basis van de grensmaand
    need_old = start < CUTOFF
    need_new = end >= CUTOFF

    if need_old and not need_new:
        # Geheel binnen de oude tabel
        return _fetch_table(TABLE_OLD, start, end)

    if need_new and not need_old:
        # Geheel binnen de nieuwe tabel
        return _fetch_table(TABLE_NEW, start, end)

    # Cross-dataset: we moeten beide tabellen bevragen en aaneenketenen.
    # Gebruik de oude tabel voor alles t/m eind 2025 (die is daar het
    # meest betrouwbaar), en de nieuwe tabel voor 2026+.
    old_records = _fetch_table(TABLE_OLD, start, OVERLAP_END)

    # Haal het overlappende jaar op uit beide tabellen om een stabiele
    # herschaalfactor te berekenen. De ratio old/new varieert per maand
    # door herweging van het CPI-mandje, dus we middelen over alle
    # beschikbare overlappende maanden.
    old_overlap = _fetch_table(TABLE_OLD, OVERLAP_START, OVERLAP_END)
    new_overlap = _fetch_table(TABLE_NEW, OVERLAP_START, OVERLAP_END)

    if not old_overlap or not new_overlap:
        return old_records

    # Bereken gemiddelde ratio over het overlappende jaar
    old_by_period = {r.period: r.cpi for r in old_overlap}
    ratios = [
        old_by_period[r.period] / r.cpi
        for r in new_overlap
        if r.period in old_by_period
    ]
    scale = sum(ratios) / len(ratios)

    # Haal alleen de maanden op die niet in de oude tabel zitten
    new_records = _fetch_table(TABLE_NEW, CUTOFF, end)

    scaled_new = [
        CPIRecord(period=r.period, cpi=r.cpi * scale)
        for r in new_records
    ]

    return old_records + scaled_new
