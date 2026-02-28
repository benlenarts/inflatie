"""CLI entry point voor de inflatie-tool.

Gebruik:
    inflatie 2020-01            # inflatie van jan 2020 tot nu
    inflatie 2020-01 2024-06    # inflatie van jan 2020 tot jun 2024
"""

import argparse
import re
import sys
from datetime import date

from inflatie.calc import InflationRow, calculate_inflation
from inflatie.cbs import fetch_cpi

# Nederlandse maandafkortingen voor de samenvattingsregel
_MONTH_ABBR = {
    "01": "jan",
    "02": "feb",
    "03": "mrt",
    "04": "apr",
    "05": "mei",
    "06": "jun",
    "07": "jul",
    "08": "aug",
    "09": "sep",
    "10": "okt",
    "11": "nov",
    "12": "dec",
}


def _format_period_short(yyyy_mm: str) -> str:
    """Formatteer 'YYYY-MM' als 'mrt 2024' voor de samenvattingsregel."""
    year, month = yyyy_mm.split("-")
    return f"{_MONTH_ABBR[month]} {year}"


def _normalize_period(value: str) -> str | None:
    """Normaliseer diverse periodenotaties naar YYYY-MM.

    Accepteert: YYYY-MM, YYYY, YY-MM, YY.
    Tweecijferige jaren worden geïnterpreteerd als 19xx (>=70) of 20xx (<70).
    Jaar zonder maand wordt geïnterpreteerd als januari.
    Geeft None terug bij ongeldige invoer.
    """
    # YYYY-MM
    if re.match(r"^\d{4}-(0[1-9]|1[0-2])$", value):
        return value
    # YY-MM
    if m := re.match(r"^(\d{2})-(0[1-9]|1[0-2])$", value):
        year = int(m.group(1))
        century = 1900 if year >= 70 else 2000
        return f"{century + year}-{m.group(2)}"
    # YYYY
    if re.match(r"^\d{4}$", value):
        return f"{value}-01"
    # YY
    if re.match(r"^\d{2}$", value):
        year = int(value)
        century = 1900 if year >= 70 else 2000
        return f"{century + year}-01"
    return None


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line argumenten.

    Accepteert 1 verplicht argument (startperiode) en 1 optioneel
    argument (eindperiode, standaard huidige maand).
    """
    parser = argparse.ArgumentParser(
        description="Bereken cumulatieve inflatie tussen twee maanden (CBS CPI-data)."
    )
    parser.add_argument(
        "start",
        help="Startperiode: YYYY-MM, YYYY, YY-MM of YY (bijv. 2020-01, 2020, 20-01, 20)",
    )
    parser.add_argument(
        "end",
        nargs="?",
        default=None,
        help="Eindperiode (standaard: huidige maand)",
    )

    args = parser.parse_args(argv)

    # Normaliseer perioden: accepteer YYYY, YY, YY-MM en YYYY-MM
    for attr in ("start", "end"):
        value = getattr(args, attr)
        if value is None:
            continue
        value = _normalize_period(value)
        if value is None:
            parser.error(
                f"Ongeldige periode voor {attr}: '{getattr(args, attr)}' "
                f"(verwacht YYYY-MM, YYYY, YY-MM of YY)"
            )
        setattr(args, attr, value)

    # Standaard eindperiode: huidige maand
    if args.end is None:
        today = date.today()
        args.end = f"{today.year}-{today.month:02d}"

    if args.start >= args.end:
        parser.error("Startperiode moet vóór de eindperiode liggen")

    return args


def format_table(rows: list[InflationRow]) -> str:
    """Formatteer de inflatietabel als leesbare tekst.

    Kolommen: Maand, CPI, Maandmutatie, Jaarmutatie, Cumulatief
    """
    header = f"{'Maand':<12}{'CPI':>8}{'Maandmutatie':>15}{'Jaarmutatie':>13}{'Cumulatief':>13}"
    separator = "-" * len(header)
    lines = [header, separator]

    for row in rows:
        mom = "—" if row.month_change is None else f"{row.month_change:+.2f}%"
        yoy = "—" if row.year_change is None else f"{row.year_change:+.1f}%"
        cum = f"{row.cumulative:.2f}%"

        lines.append(
            f"{row.period:<12}{row.cpi:>8.2f}{mom:>15}{yoy:>13}{cum:>13}"
        )

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    """Hoofdfunctie: parse argumenten, haal data op, bereken en toon resultaat."""
    args = parse_args(argv)

    # Haal 12 maanden vóór de startperiode op zodat we jaarmutatie
    # kunnen berekenen voor de eerste maanden in de reeks.
    start_year, start_month = args.start.split("-")
    lookback_start = f"{int(start_year) - 1}-{start_month}"

    try:
        lookback = fetch_cpi(lookback_start, args.start)
        records = fetch_cpi(args.start, args.end)
    except Exception as e:
        print(f"Fout bij ophalen CBS-data: {e}", file=sys.stderr)
        sys.exit(1)

    if not records:
        print("Geen CPI-data gevonden voor de opgegeven periode.", file=sys.stderr)
        sys.exit(1)

    rows = calculate_inflation(records, lookback=lookback)

    # Samenvattingsregel
    start_label = _format_period_short(rows[0].period)
    end_label = _format_period_short(rows[-1].period)
    total = rows[-1].cumulative
    print(f"\nInflatie {start_label} → {end_label}: {total:.2f}%\n")

    # Detailtabel
    print(format_table(rows))


if __name__ == "__main__":
    main()
