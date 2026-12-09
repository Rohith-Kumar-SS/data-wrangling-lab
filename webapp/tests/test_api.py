"""End-to-end checks of every endpoint against the real files.

Run from D:\\DataWrangling\\webapp:   python -m pytest -q tests
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from fastapi.testclient import TestClient

import server

client = TestClient(server.app)


def get(path, **kw):
    r = client.get(path, **kw)
    assert r.status_code == 200, (path, r.status_code, r.text[:300])
    return r.json()


def test_health_and_overview():
    h = get("/api/health")
    assert h["ok"] and h["pandas"]
    o = get("/api/overview")
    assert o["records"] == 4656 and o["countries"] == 194
    assert [f["records"] for f in o["files"]] == [4656, 4656, 4656]
    assert o["xml_metadata_lines"] == 12190


def test_rosetta_matches_across_formats():
    r = get("/api/rosetta", params={"iso3": "AND", "year": 1990, "sex": "BTSX", "gho": "WHOSIS_000001"})
    assert r["fact_id"] == "4209597" and r["line"] == 2
    val = lambda segs, f: next(s["t"] for s in segs if s.get("f") == f and s.get("r") == "value")
    assert val(r["csv"]["row"], "country") == '"Andorra"'
    assert val(r["json"], "numeric") == "77.00000"
    assert val(r["xml"], "country") == "AND"
    assert r["python"]["ElementTree"]["NUMERIC"] == "77.00000"
    # rebuilding the segments gives back the exact raw text
    assert "".join(s["t"] for s in r["xml"]).startswith("<Observation FactID=")
    assert client.get("/api/rosetta", params={"iso3": "XXX"}).status_code == 404


def test_scripts_listed_with_notes():
    s = get("/api/scripts")
    assert [x["name"] for x in s] == server.SCRIPTS
    assert all(x["exists"] and x["notes"] for x in s)


@pytest.mark.parametrize("method,count", [("csv_reader", 4657), ("csv_dictreader", 4656), ("json_loads", 4656),
                                          ("xml_etree", 4656), ("pandas_csv", 4656), ("pandas_json", 4656),
                                          ("pandas_xml", 4656)])
def test_inspect(method, count):
    d = get(f"/api/inspect/{method}", params={"n": 2})
    assert d["count"] == count and d["notes"]


def test_run_script_for_real():
    d = client.post("/api/scripts/import_csv_dict_data.py/run").json()
    assert d["returncode"] == 0 and d["stdout_lines"] == 4656
    bad = client.post("/api/scripts/not_a_script.py/run")
    assert bad.status_code == 404


def test_verify_all_formats_agree():
    v = get("/api/verify")
    assert v["agree"] is True
    assert v["csv_vs_json"]["identical"] == v["csv_vs_xml"]["identical"] == 4656
    assert len(v["steps"]) == 6 and len(v["matrix"]["rows"]) == 5


def test_quality():
    q = get("/api/quality")
    drops = {p["column"] for p in q["profile"] if p["verdict"] == "drop"}
    assert drops == {"Low", "High", "Comments", "PUBLISH STATES", "Display Value"}
    assert q["wide"]["shape"] == [1746, 9] and q["wide"]["missing"] == 582


def test_explore_and_export():
    e = get("/api/explore", params={"gho": "WHOSIS_000001", "year": 2012, "sex": "BTSX"})
    assert e["count"] == e["total"] == 194
    f = get("/api/explore", params={"regions": "AFR", "incomes": "WB_LI", "q": "a"})
    assert 0 < f["count"] < 194 and all(r["region_code"] == "AFR" for r in f["rows"])
    bad = client.get("/api/explore", params={"gho": "WHOSIS_000002", "year": 1990})
    assert bad.status_code == 400 and "2000" in bad.json()["detail"]
    csv = client.get("/api/export", params={"fmt": "csv", "regions": "SEAR"})
    assert csv.status_code == 200 and csv.text.count("\n") == 12  # header + 11 countries
    assert client.get("/api/export/tidy", params={"shape": "wide"}).text.count("\n") == 1747


def test_country_and_insights():
    c = get("/api/country/jpn")
    assert c["name"] == "Japan" and c["rank_2012"]["rank"] == 1
    assert len(c["series"]["WHOSIS_000002"]["BTSX"]) == 2
    i = get("/api/insights")
    assert i["improved"] + i["declined"] <= i["countries"] == 194
    assert i["losses"][0]["country"] == "Lesotho"


def test_page_served():
    r = client.get("/")
    assert r.status_code == 200 and "Wrangle Lab" in r.text
