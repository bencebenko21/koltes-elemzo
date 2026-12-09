"""A Content-Length ellenőrzése (SPEC 9.1), adatbázis nélkül."""

import pytest

from koltes.api import MAX_UPLOAD_BYTES, MULTIPART_OVERHEAD, check_content_length

LIMIT = MAX_UPLOAD_BYTES + MULTIPART_OVERHEAD


@pytest.mark.parametrize("value", [None, "0", "1", str(LIMIT)])
def test_accepted(value):
    assert check_content_length(value) is None


@pytest.mark.parametrize("value", [str(LIMIT + 1), "9" * 19, "9" * 5000])
def test_too_large(value):
    assert check_content_length(value) == 413


# a "²" és a "١" (arab-indiai egy) str.isdigit() szerint számjegy, de az int() nem fogadja el
@pytest.mark.parametrize("value", ["", "abc", "-1", "+1", "1e6", " 10", "10 ", "1.0", "²", "١"])
def test_invalid(value):
    assert check_content_length(value) == 400
