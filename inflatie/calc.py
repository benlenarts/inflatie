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
    cumulative: float


def calculate_inflation(records: list[CPIRecord]) -> list[InflationRow]:
    """Bereken maandmutatie en cumulatieve inflatie voor een reeks CPI-records.

    De cumulatieve inflatie wordt berekend ten opzichte van de eerste maand
    in de reeks: ((CPI_huidig / CPI_start) - 1) * 100.

    Args:
        records: Chronologisch gesorteerde lijst van CPI-records.

    Returns:
        Lijst van InflationRow's met berekende mutaties.
    """
    if not records:
        return []

    base_cpi = records[0].cpi
    rows: list[InflationRow] = []

    for i, record in enumerate(records):
        if i == 0:
            month_change = None
        else:
            # Maandmutatie: procentuele verandering t.o.v. vorige maand
            prev_cpi = records[i - 1].cpi
            month_change = ((record.cpi / prev_cpi) - 1) * 100

        # Cumulatieve inflatie: procentuele verandering t.o.v. startmaand
        cumulative = ((record.cpi / base_cpi) - 1) * 100

        rows.append(
            InflationRow(
                period=record.period,
                cpi=record.cpi,
                month_change=month_change,
                cumulative=cumulative,
            )
        )

    return rows
