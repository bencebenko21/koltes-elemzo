from datetime import date
from decimal import Decimal

from koltes.report import money, monthly_summary


def test_money_format():
    assert money(Decimal("5")) == "5.00"
    assert money(Decimal("-1234.5")) == "-1234.50"
    assert money(Decimal("0")) == "0.00"


def test_empty():
    assert monthly_summary([]) == []


def test_monthly_summary():
    items = [
        (date(2026, 2, 3), Decimal("-500"), "élelmiszer"),
        (date(2026, 1, 5), Decimal("450000"), "jövedelem"),
        (date(2026, 1, 6), Decimal("-1234.50"), "élelmiszer"),
        (date(2026, 1, 7), Decimal("-765.50"), "élelmiszer"),
        (date(2026, 1, 8), Decimal("2000"), "egyéb"),
        (date(2026, 1, 9), Decimal("-3000"), "egyéb"),
    ]
    assert monthly_summary(items) == [
        {
            "month": "2026-01",
            "income": "452000.00",
            "expense": "5000.00",
            "net": "447000.00",
            "by_category": {
                "egyéb": "-1000.00",
                "jövedelem": "450000.00",
                "élelmiszer": "-2000.00",
            },
        },
        {
            "month": "2026-02",
            "income": "0.00",
            "expense": "500.00",
            "net": "-500.00",
            "by_category": {"élelmiszer": "-500.00"},
        },
    ]


def test_exact_decimal_sum():
    # float-tal 0.1 + 0.2 != 0.3; Decimal-lal pontos
    items = [(date(2026, 1, 1), Decimal("0.1"), "x"), (date(2026, 1, 2), Decimal("0.2"), "x")]
    assert monthly_summary(items)[0]["by_category"] == {"x": "0.30"}
