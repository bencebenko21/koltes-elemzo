"""CSV-ellenőrzés (SPEC 3, 9.1). Tiszta függvény: bájtokból sorok vagy soronkénti hibák."""

import csv
import io
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

HEADER = ["date", "description", "amount"]
MAX_ERRORS = 100
MAX_DESCRIPTION = 200
# NUMERIC(12,2): legfeljebb 10 egész jegy
MAX_ABS_AMOUNT = Decimal("9999999999.99")

_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_AMOUNT_RE = re.compile(r"-?[0-9]+(\.[0-9]{1,2})?")


@dataclass(frozen=True)
class Row:
    line: int
    date: date
    description: str
    amount: Decimal


@dataclass(frozen=True)
class LineError:
    line: int
    message: str


@dataclass(frozen=True)
class ParseResult:
    rows: list[Row]
    errors: list[LineError]

    @property
    def ok(self) -> bool:
        return not self.errors


def _fail(line: int, message: str) -> ParseResult:
    return ParseResult(rows=[], errors=[LineError(line, message)])


def parse_csv(data: bytes) -> ParseResult:
    """A teljes fájl ellenőrzése. Ha bármely sor hibás, a `rows` üres, az `errors` nem.

    A `line` a fájl fizikai sorszáma (fejléc = 1); több soros, idézett mezőnél a rekord első sora.
    """
    try:
        text = data.decode("utf-8-sig")  # az elején álló BOM megengedett
    except UnicodeDecodeError as e:
        return _fail(data[: e.start].count(b"\n") + 1, "a fájl nem UTF-8 kódolású")

    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    rows: list[Row] = []
    errors: list[LineError] = []
    prev_line = 0
    try:
        for record in reader:
            line = prev_line + 1
            prev_line = reader.line_num
            if line == 1:
                if record != HEADER:
                    return _fail(1, "a fejléc pontosan ez kell legyen: date,description,amount")
                continue
            row, messages = _check_record(line, record)
            if messages:
                errors.append(LineError(line, "; ".join(messages)))
                if len(errors) >= MAX_ERRORS:
                    break
            elif row is not None:
                rows.append(row)
    except csv.Error as e:
        errors.append(LineError(prev_line + 1, f"hibás CSV-formátum: {e}"))

    if errors:
        return ParseResult(rows=[], errors=errors[:MAX_ERRORS])
    if prev_line == 0:
        return _fail(1, "nincs adatsor (üres fájl)")
    if not rows:
        return _fail(1, "nincs adatsor")
    return ParseResult(rows=rows, errors=[])


def _check_record(line: int, record: list[str]) -> tuple[Row | None, list[str]]:
    if not record:
        return None, ["üres sor"]
    if len(record) != len(HEADER):
        return None, [f"3 mező kell, {len(record)} van"]

    raw_date, raw_description, raw_amount = record
    messages: list[str] = []

    parsed_date: date | None = None
    if _DATE_RE.fullmatch(raw_date):
        try:
            parsed_date = date.fromisoformat(raw_date)
        except ValueError:
            pass
    if parsed_date is None:
        messages.append(f"érvénytelen dátum: {raw_date!r} (YYYY-MM-DD, létező nap)")

    description = raw_description.strip()
    if not description:
        messages.append("üres leírás")
    elif len(description) > MAX_DESCRIPTION:
        messages.append(f"a leírás legfeljebb {MAX_DESCRIPTION} karakter lehet")

    amount: Decimal | None = None
    if not _AMOUNT_RE.fullmatch(raw_amount):
        messages.append(f"érvénytelen összeg: {raw_amount!r} (pl. -1234.50)")
    else:
        amount = Decimal(raw_amount)
        if amount == 0:
            messages.append("az összeg nem lehet 0")
        elif abs(amount) > MAX_ABS_AMOUNT:
            messages.append("az összeg túl nagy (legfeljebb 10 egész jegy)")

    if messages:
        return None, messages
    assert parsed_date is not None and amount is not None
    return Row(line=line, date=parsed_date, description=description, amount=amount), []
