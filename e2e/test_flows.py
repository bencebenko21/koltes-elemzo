"""A SPEC 2. fejezetének három felhasználói folyamata és a kézi teszt oldala, futó példány ellen."""

from helpers import upload, wait_final


def _good_csv(run_id: str) -> str:
    # két hónap; a kulcsszavak a rules/categories.toml 1. verziója szerint
    return (
        "date,description,amount\n"
        f"2026-01-05,Fizetés januári {run_id},500000.00\n"
        f"2026-01-10,Sarki bolt {run_id},-12345.50\n"
        f"2026-01-20,Albérlet {run_id},-150000\n"
        f"2026-02-03,Benzinkút {run_id},-20000.25\n"
        f"2026-02-14,Ajándék {run_id},-5000\n"
    )


def test_1_upload_and_processing(client, run_id):
    """1. folyamat: feltöltés, azonosító, állapot `done`-ig; azonos fájl nem jön létre kétszer."""
    content = _good_csv(run_id)
    r = upload(client, content)
    assert r.status_code == 202, r.text
    created = r.json()
    assert created["status"] == "queued"

    final = wait_final(client, created["id"])
    assert final["status"] == "done", final
    assert final["errors"] == []
    assert final["attempts"] >= 1
    assert isinstance(final["rules_version"], int)

    again = upload(client, content)
    assert again.status_code == 200, again.text
    assert again.json() == {"id": created["id"], "status": "done"}


def test_2_report(client, run_id):
    """2. folyamat: a kész feltöltés havi és kategóriánkénti összesítője."""
    r = upload(client, _good_csv(run_id))
    assert r.status_code == 202, r.text
    upload_id = r.json()["id"]
    assert wait_final(client, upload_id)["status"] == "done"

    report = client.get(f"/api/uploads/{upload_id}/report")
    assert report.status_code == 200, report.text
    body = report.json()
    assert body["upload_id"] == upload_id
    assert body["currency"] == "HUF"
    assert body["months"] == [
        {
            "month": "2026-01",
            "income": "500000.00",
            "expense": "162345.50",
            "net": "337654.50",
            "by_category": {
                "jövedelem": "500000.00",
                "élelmiszer": "-12345.50",
                "lakhatás": "-150000.00",
            },
        },
        {
            "month": "2026-02",
            "income": "0.00",
            "expense": "25000.25",
            "net": "-25000.25",
            "by_category": {"közlekedés": "-20000.25", "egyéb": "-5000.00"},
        },
    ]


def test_3_failure_and_recovery(client, run_id):
    """3. folyamat: hibás CSV `failed` soronkénti hibákkal; a javított fájl feldolgozódik."""
    bad = (
        "date,description,amount\n"
        f"2026-03-01,Piac {run_id},-3000\n"
        f"2026-02-30,Mozi {run_id},-2500\n"
        f"2026-03-05,Kávézó {run_id},abc\n"
    )
    r = upload(client, bad)
    assert r.status_code == 202, r.text
    bad_id = r.json()["id"]

    final = wait_final(client, bad_id)
    assert final["status"] == "failed", final
    errors = final["errors"]
    assert [e["line"] for e in errors] == [3, 4]
    assert errors[0]["message"].startswith("érvénytelen dátum")
    assert errors[1]["message"].startswith("érvénytelen összeg")
    assert client.get(f"/api/uploads/{bad_id}/report").status_code == 409

    # validálási hiba végleges: ugyanaz a fájl újra 200, változás nélkül (SPEC 9.3)
    again = upload(client, bad)
    assert again.status_code == 200, again.text
    assert again.json() == {"id": bad_id, "status": "failed"}

    fixed = bad.replace("2026-02-30", "2026-02-28").replace(",abc\n", ",-1800\n")
    r = upload(client, fixed)
    assert r.status_code == 202, r.text
    fixed_id = r.json()["id"]
    assert fixed_id != bad_id

    assert wait_final(client, fixed_id)["status"] == "done"
    report = client.get(f"/api/uploads/{fixed_id}/report")
    assert report.status_code == 200, report.text
    months = {m["month"]: m for m in report.json()["months"]}
    assert months["2026-02"]["by_category"] == {"szórakozás": "-2500.00"}
    assert months["2026-03"]["by_category"] == {
        "élelmiszer": "-3000.00",
        "vendéglátás": "-1800.00",
    }


def test_4_index_page(client):
    """A kézi teszt oldala a futó példányban: az image tartalmazza a statikus HTML-fájlt (0015)."""
    r = client.get("/")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/html")
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert 'enctype="multipart/form-data"' in r.text
    assert 'id="upload-form"' in r.text
