"""Berekeningslogica voor inflatie.

Pure functies zonder I/O: berekent maandmutaties en cumulatieve inflatie
op basis van CPI-records.
"""

from dataclasses import dataclass

from inflatie.cbs import CPIRecord


@dataclass
class InflationRow:
    """Eén rij in de inflatietabel.

    Attributes:
        period: Maand in 'YYYY-MM' formaat
        cpi: CPI-indexcijfer voor deze maand
        month_change: Procentuele verandering t.o.v. vorige maand (None voor eerste maand)
        cumulative: Cumulatieve inflatie t.o.v. de eerste maand in de reeks
    """

    period: str
    cpi: float
    month_change: float | None
    year_change: float | None
    cumulative: float


def calculate_inflation(
    records: list[CPIRecord],
    lookback: list[CPIRecord] | None = None,
) -> list[InflationRow]:
    """Bereken maandmutatie, jaarmutatie en cumulatieve inflatie.

    De cumulatieve inflatie wordt berekend ten opzichte van de eerste maand
    in de reeks: ((CPI_huidig / CPI_start) - 1) * 100.

    Args:
        records: Chronologisch gesorteerde lijst van CPI-records.
        lookback: Optionele extra records van de 12 maanden vóór de reeks,
            nodig om jaarmutatie te berekenen voor de eerste maanden.

    Returns:
        Lijst van InflationRow's met berekende mutaties.
    """
    if not records:
        return []

    # Bouw een lookup van CPI per periode voor jaarmutatie.
    # Bevat zowel de lookback-records als de hoofdreeks.
    cpi_by_period: dict[str, float] = {}
    for r in lookback or []:
        cpi_by_period[r.period] = r.cpi
    for r in records:
        cpi_by_period[r.period] = r.cpi

    base_cpi = records[0].cpi
    rows: list[InflationRow] = []

    for i, record in enumerate(records):
        if i == 0:
            month_change = None
        else:
            prev_cpi = records[i - 1].cpi
            month_change = ((record.cpi / prev_cpi) - 1) * 100

        # Jaarmutatie: CPI t.o.v. dezelfde maand vorig jaar
        year, month = record.period.split("-")
        prev_year_period = f"{int(year) - 1}-{month}"
        prev_year_cpi = cpi_by_period.get(prev_year_period)
        if prev_year_cpi is not None:
            year_change = ((record.cpi / prev_year_cpi) - 1) * 100
        else:
            year_change = None

        cumulative = ((record.cpi / base_cpi) - 1) * 100

        rows.append(
            InflationRow(
                period=record.period,
                cpi=record.cpi,
                month_change=month_change,
                year_change=year_change,
                cumulative=cumulative,
            )
        )

    return rows
