"""Runs every tool in the self-test plan against the sample PDFs, in a throwaway workspace.

    .venv\\Scripts\\python.exe -m pytest -q tests
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ["PDFPRESS_WORK"] = tempfile.mkdtemp(prefix="pdfpress_test_")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

from app import runner  # noqa: E402
from app.core import parse_pages, read_log  # noqa: E402
from app.registry import REQUIREMENTS, TOOLS  # noqa: E402

MADE: dict = {}


@pytest.mark.parametrize("tool,sample,params", runner.SELFTEST, ids=[f"{t}-{i}" for i, (t, _, _) in enumerate(runner.SELFTEST)])
def test_tool(tool, sample, params):
    fid = runner._resolve(("@" + sample) if sample and not sample.startswith("@") else sample, MADE) if sample else None
    res = runner.execute(tool, fid, runner._resolve(params, MADE), source="test")
    for o in res["outputs"]:
        if o.get("fid") and tool == "protect":
            MADE["protected"] = o["fid"]
        if o.get("fid") and tool == "redact":
            MADE["redacted"] = o["fid"]
    assert res["ok"], res["error"]
    assert res["steps"], "every run should record at least one library step"
    for o in res["outputs"]:
        assert o["bytes"] > 0, o["name"]


def test_every_requirement_has_a_tool():
    for n in REQUIREMENTS:
        assert any(n in t["reqs"] for t in TOOLS), n


def test_every_tool_is_in_the_selftest():
    covered = {t for t, _, _ in runner.SELFTEST}
    assert {t["id"] for t in TOOLS} <= covered


def test_log_written():
    assert len(read_log()) >= len(runner.SELFTEST)


def test_page_ranges():
    assert parse_pages("1-3, 5", 6) == [0, 1, 2, 4]
    assert parse_pages("last", 4) == [3]
    assert parse_pages("odd", 5) == [0, 2, 4]
    assert parse_pages("3-1", 5) == [2, 1, 0]
    with pytest.raises(Exception):
        parse_pages("9", 3)
