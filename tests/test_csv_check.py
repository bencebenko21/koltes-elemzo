from datetime import date
from decimal import Decimal

import pytest

from koltes.csv_check import LineError, parse_csv

HEADER = "date,description,amount\n"


def csv_bytes(*lines: str, header: str = HEADER) -> bytes:
    return (header + "".join(line + "\n" for line in lines)).encode("utf-8")


def only_error(data: bytes) -> LineError:
    result = parse_csv(data)
    assert not result.ok and result.rows == []
    assert len(result.errors) == 1, result.errors
    return result.errors[0]


def test_valid_file():
    result = parse_csv(csv_bytes("2026-01-05,Fizetés,450000", "2026-01-06,  Pékség  ,-1234.5"))
    assert result.ok
    assert [(r.line, r.date, r.description, r.amount) for r in result.rows] == [
        (2, date(2026, 1, 5), "Fizetés", Decimal("450000")),
        (3, date(2026, 1, 6), "Pékség", Decimal("-1234.5")),
    ]


def test_bom_allowed_and_crlf():
    data = b"\xef\xbb\xbf" + b"date,description,amount\r\n2026-01-05,Bolt,-100\r\n"
    result = parse_csv(data)
    assert result.ok and len(result.rows) == 1


def test_not_utf8_reports_line():
    data = csv_bytes("2026-01-05,Bolt,-100") + "2026-01-06,Árvíztűrő,-1\n".encode("iso-8859-2")
    assert only_error(data) == LineError(3, "a fájl nem UTF-8 kódolású")


@pytest.mark.parametrize(
    "header",
    [
        "date,description\n",
        "date,description,amount,extra\n",
        "description,date,amount\n",
        "Date,Description,Amount\n",
        "date, description, amount\n",
    ],
)
def test_wrong_header(header):
    error = only_error(csv_bytes("2026-01-05,Bolt,-100", header=header))
    assert error.line == 1 and "fejléc" in error.message


def test_empty_file():
    assert only_error(b"").message.startswith("nincs adatsor")


def test_header_only():
    assert only_error(csv_bytes()) == LineError(1, "nincs adatsor")


@pytest.mark.parametrize("value", ["2026-02-30", "2026-13-01", "2026-1-05", "20260105", "", "x"])
def test_invalid_date(value):
    error = only_error(csv_bytes(f"{value},Bolt,-100"))
    assert error.line == 2 and "érvénytelen dátum" in error.message


def test_leap_day_valid():
    assert parse_csv(csv_bytes("2028-02-29,Bolt,-100")).ok


def test_description_blank():
    assert only_error(csv_bytes("2026-01-05,   ,-100")) == LineError(2, "üres leírás")


def test_description_length_limit():
    assert parse_csv(csv_bytes(f"2026-01-05,{'a' * 200},-100")).ok
    error = only_error(csv_bytes(f"2026-01-05,{'a' * 201},-100"))
    assert "legfeljebb 200" in error.message


@pytest.mark.parametrize("value", ["100", "-100", "0.5", "-12.34", "9999999999.99"])
def test_valid_amounts(value):
    assert parse_csv(csv_bytes(f"2026-01-05,Bolt,{value}")).ok


@pytest.mark.parametrize("value", ["1.234", "+5", "1,5", "1e3", " 5", "", "-", ".5", "5.", "١٢"])
def test_invalid_amount_format(value):
    error = only_error(csv_bytes(f'2026-01-05,Bolt,"{value}"'))
    assert "érvénytelen összeg" in error.message


@pytest.mark.parametrize("value", ["0", "-0", "0.00", "-0.0"])
def test_zero_amount(value):
    assert only_error(csv_bytes(f"2026-01-05,Bolt,{value}")).message == "az összeg nem lehet 0"


def test_amount_too_large():
    error = only_error(csv_bytes("2026-01-05,Bolt,10000000000"))
    assert error == LineError(2, "az összeg túl nagy (legfeljebb 10 egész jegy)")
    assert only_error(csv_bytes("2026-01-05,Bolt,-10000000000.00")).line == 2


@pytest.mark.parametrize(
    ("line", "message"),
    [("2026-01-05,Bolt", "3 mező kell, 2 van"), ("2026-01-05,Bolt,-1,x", "3 mező kell, 4 van")],
)
def test_wrong_column_count(line, message):
    assert only_error(csv_bytes(line)) == LineError(2, message)


def test_blank_line_is_error():
    assert only_error(csv_bytes("2026-01-05,Bolt,-1", "", "2026-01-06,Bolt,-2")) == LineError(
        3, "üres sor"
    )


def test_quoted_field_with_comma():
    result = parse_csv(csv_bytes('2026-01-05,"Bolt, Kft.",-100'))
    assert result.ok and result.rows[0].description == "Bolt, Kft."


def test_physical_line_numbers_after_multiline_field():
    data = csv_bytes('2026-01-05,"két\nsoros",-1', "2026-01-06,Bolt,0")
    assert only_error(data) == LineError(4, "az összeg nem lehet 0")


@pytest.mark.parametrize(
    "line",
    [
        '2026-01-05,"Bolt"x,-1',  # szöveg a záró idézőjel után
        '2026-01-05,"Bolt,-1',  # le nem zárt idézőjel a fájl végéig
    ],
)
def test_bad_quoting(line):
    error = only_error(csv_bytes(line))
    assert error.line == 2 and "hibás CSV-formátum" in error.message


def test_lone_quote_inside_unquoted_field_is_accepted():
    # A Python csv modul (strict módban is) elfogadja; a mező tartalma szó szerint megmarad.
    result = parse_csv(csv_bytes('2026-01-05,Bo"lt,-1'))
    assert result.ok and result.rows[0].description == 'Bo"lt'


def test_multiple_errors_in_one_line_are_joined():
    error = only_error(csv_bytes("2026-02-30,,0"))
    assert error.line == 2
    assert error.message.count(";") == 2


def test_all_bad_lines_listed_one_good_line_not_returned():
    result = parse_csv(csv_bytes("2026-01-05,Bolt,0", "2026-01-06,Bolt,-1", "x,Bolt,-1"))
    assert result.rows == []
    assert [e.line for e in result.errors] == [2, 4]


def test_at_most_100_errors():
    result = parse_csv(csv_bytes(*["2026-01-05,Bolt,0"] * 150))
    assert len(result.errors) == 100
    assert result.errors[-1].line == 101
