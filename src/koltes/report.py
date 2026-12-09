"""Havi és kategóriánkénti összesítő (SPEC 9.5). Tiszta függvény, a riport `months` része."""

from collections import defaultdict
from collections.abc import Iterable
from datetime import date
from decimal import Decimal

_CENT = Decimal("0.01")


def money(value: Decimal) -> str:
    """2 tizedesjegyű szöveg, pl. `-1234.50`."""
    return format(value.quantize(_CENT), "f")


def monthly_summary(items: Iterable[tuple[date, Decimal, str]]) -> list[dict]:
    """Tételek (dátum, előjeles összeg, kategória) -> havi összesítő, hónap szerint rendezve.

    `income` a pozitív, `expense` a negatív tételek összege abszolút értékben, `net` a kettő
    különbsége; a `by_category` előjeles összeget ad, kategórianév szerint rendezve.
    """
    income: dict[str, Decimal] = defaultdict(Decimal)
    expense: dict[str, Decimal] = defaultdict(Decimal)
    by_category: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))

    for day, amount, category in items:
        month = f"{day.year:04d}-{day.month:02d}"
        if amount > 0:
            income[month] += amount
        else:
            expense[month] += -amount
        by_category[month][category] += amount

    return [
        {
            "month": month,
            "income": money(income[month]),
            "expense": money(expense[month]),
            "net": money(income[month] - expense[month]),
            "by_category": {c: money(v) for c, v in sorted(by_category[month].items())},
        }
        for month in sorted(by_category)
    ]
