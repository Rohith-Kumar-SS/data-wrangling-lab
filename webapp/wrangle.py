"""Wrangling engine behind the web page.

Reads the three WHO files (CSV, JSON, XML) the same ways the five scripts in
D:\\DataWrangling do, decodes the XML codes with its own <Metadata>, checks the
three formats hold the same 4,656 observations, and serves tidy slices of the
data to the page. Everything here is plain Python + pandas; server.py only
wraps these functions in HTTP endpoints.
"""
from __future__ import annotations

import csv
import io
import json
import locale
import os
import platform
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

DATA_DIR = Path(os.environ.get("DW_DATA_DIR", Path(__file__).resolve().parent.parent))
FILES = {"csv": "data-text.csv", "json": "data-text.json", "xml": "data-text.xml"}

# The 12 columns of the CSV/JSON, and the short keys the page uses for them.
COLUMNS = ["Indicator", "PUBLISH STATES", "Year", "WHO region", "World Bank income group",
           "Country", "Sex", "Display Value", "Numeric", "Low", "High", "Comments"]
KEYS = ["indicator", "publish", "year", "region", "income", "country", "sex",
        "display", "numeric", "low", "high", "comments"]
COL_KEY = dict(zip(COLUMNS, KEYS))
# XML <Dim Category="..."> -> page key
XML_KEY = {"GHO": "indicator", "PUBLISHSTATE": "publish", "YEAR": "year", "REGION": "region",
           "WORLDBANKINCOMEGROUP": "income", "COUNTRY": "country", "SEX": "sex"}

INDICATOR_SHORT = {
    "WHOSIS_000001": "Life expectancy at birth",
    "WHOSIS_000015": "Life expectancy at age 60",
    "WHOSIS_000002": "Healthy life expectancy (HALE) at birth",
}
INDICATOR_ORDER = ["WHOSIS_000001", "WHOSIS_000015", "WHOSIS_000002"]
SEX_ORDER = ["BTSX", "FMLE", "MLE"]
INCOME_ORDER = ["WB_LI", "WB_LMI", "WB_UMI", "WB_HI"]

SCRIPTS = ["import_csv_data.py", "import_csv_dict_data.py", "import_json_data.py",
           "import_xml_data.py", "import_with_pandas.py"]

# Line notes for each script. Each note is matched to a line by a snippet of
# that line's text, so the notes survive if the scripts are edited.
SCRIPT_GUIDE = {
    "import_csv_data.py": {
        "title": "csv.reader",
        "format": "csv",
        "summary": "Reads the CSV row by row. Every row, header included, becomes a list of strings.",
        "notes": [
            ("import csv", "The csv module ships with Python, so nothing to install."),
            ("csvfile = open(", "Opens the file as text. No encoding is given, so Windows uses its default (cp1252 here) instead of UTF-8. The path is relative: the script must run from D:\\DataWrangling."),
            ("csv.reader(", "Wraps the file in a lazy reader. Nothing is read until the loop asks for the next row."),
            ("for row in reader", "Each turn splits one line on commas and strips the quotes. The first row is the header."),
            ("print(row)", "Prints a list like ['Life expectancy at birth (years)', 'Published', '1990', ...]. Numbers stay text: '1990', '77.00000'."),
        ],
    },
    "import_csv_dict_data.py": {
        "title": "csv.DictReader",
        "format": "csv",
        "summary": "Uses the header line as keys, so each row becomes a dict. Values are still strings.",
        "notes": [
            ("import csv", "Same standard-library module as the first script."),
            ("csvfile = open(", "Same file, same default encoding, so Côte d'Ivoire is read as CÃ´te d'Ivoire on this PC."),
            ("csv.DictReader(", "Reads the first line as field names, then returns every later line as a dict keyed by them."),
            ("for row in reader", "4,656 rows, because the header is used up as keys instead of being returned."),
            ("print(row)", "Prints {'Indicator': ..., 'Year': '1990', ..., 'Low': ''}. Empty cells come back as '' (an empty string), not None."),
        ],
    },
    "import_json_data.py": {
        "title": "json.loads",
        "format": "json",
        "summary": "Loads the whole JSON array in one go. JSON keeps numbers as numbers.",
        "notes": [
            ("import json", "Standard-library JSON parser."),
            ("open('data-text.json').read()", "Reads the entire 1.6 MB file into one string, again with the Windows default encoding."),
            ("json.loads(", "Turns the text into a Python list of 4,656 dicts. Year arrives as int and Numeric as float, unlike the CSV."),
            ("for item in data", "Walks the list in file order."),
            ("print(item)", "Prints one dict per line. Low, High and Comments are still '' because the export wrote empty strings."),
        ],
    },
    "import_xml_data.py": {
        "title": "ElementTree",
        "format": "xml",
        "summary": "Builds the XML tree, skips the metadata and turns each <Observation> into a dict of codes.",
        "notes": [
            ("from xml.etree", "ElementTree, the standard-library XML parser."),
            ("ET.parse(", "Reads the whole 2.5 MB document into a tree: 12,190 lines of <Metadata>, then the <Data> block."),
            ("root = tree.getroot()", "The root element is <GHO>."),
            ("print(root)", "Prints <Element 'GHO' at 0x...>, the object, not its content."),
            ("root.find('Data')", "Jumps straight to <Data>, which holds the 4,656 <Observation> elements."),
            ("for observation in data", "One <Observation> is one record."),
            ("for item in observation", "Its children are seven <Dim> tags and one <Value> tag."),
            ("lookup_key = list(", "Takes the first attribute name: 'Category' for <Dim>, 'Numeric' for <Value>. This depends on the attribute order in the file."),
            ("if lookup_key == 'Numeric'", "The measurement. It stays the string '77.00000'."),
            ("rec_key = item.attrib[lookup_key]", "For <Dim Category=\"COUNTRY\" Code=\"AND\"/> the key becomes 'COUNTRY'..."),
            ("rec_value = item.attrib['Code']", "...and the value the code 'AND'. Countries, sexes and regions stay as codes; the readable names are in <Metadata>."),
            ("all_data.append(record)", "Collects the 4,656 dicts in a list."),
            ("print(all_data)", "Prints the entire list as one very long line (about 1 MB of text)."),
        ],
    },
    "import_with_pandas.py": {
        "title": "pandas",
        "format": "all",
        "summary": "Loads all three files into DataFrames. pandas guesses a type for every column.",
        "notes": [
            ("import pandas", "pandas reads each format into a table (DataFrame)."),
            ("pd.read_csv(", "Reads as UTF-8 by default, so names are correct. Year becomes int64, Numeric float64, and the empty Low/High/Comments become NaN."),
            ("pd.read_json(", "Same 4,656 × 12 table, but different types: Numeric comes back as int64, and Low/High/Comments as empty strings, not NaN."),
            ("xsl = b\"\"\"", "An XSLT stylesheet. It rewrites every <Observation> as one flat <row>, e.g. <YEAR>1990</YEAR>, so pandas can read it."),
            ("pd.read_xml(", "Fails with pandas 3.x: stylesheet= no longer accepts raw bytes. Wrapping it as io.BytesIO(xsl) fixes it. The rows keep the XML codes (AND, BTSX)."),
        ],
    },
}


def _ms(t0: float) -> float:
    return round((time.perf_counter() - t0) * 1000, 2)


def _type_name(v) -> str:
    if v is None:
        return "None"
    if isinstance(v, float) and v != v:
        return "NaN"
    try:
        if pd.isna(v):
            return "NaN"
    except (TypeError, ValueError):
        pass
    return type(v).__name__


def _jsonable(v):
    """Make numpy / pandas scalars safe for JSON."""
    if v is None:
        return None
    if hasattr(v, "item"):
        v = v.item()
    if isinstance(v, float) and v != v:
        return None
    return v


class Store:
    """Loads the three files once and answers every question the page asks."""

    def __init__(self, data_dir: Path = DATA_DIR):
        self.dir = Path(data_dir)
        self.paths = {k: self.dir / v for k, v in FILES.items()}
        missing = [str(p) for p in self.paths.values() if not p.exists()]
        if missing:
            raise FileNotFoundError("Data files not found: " + ", ".join(missing))
        t0 = time.perf_counter()
        self.text = {k: p.read_text(encoding="utf-8") for k, p in self.paths.items()}
        self.default_encoding = locale.getpreferredencoding(False)
        self._load_metadata()
        self._index_raw()
        self._build_tidy()
        self.load_ms = _ms(t0)

    # ------------------------------------------------------------------ load
    def _load_metadata(self):
        root = ET.parse(self.paths["xml"]).getroot()
        self.xml_root = root
        meta = root.find("Metadata")
        self.dims: dict[str, dict] = {}
        for d in meta.findall("Dimension"):
            codes, seq = {}, {}
            for c in d.findall("Code"):
                codes[c.get("Label")] = c.findtext("Display")
                seq[c.get("Label")] = int(c.get("DisplaySequence") or 0)
            self.dims[d.get("Label")] = {"display": d.findtext("Display"), "codes": codes, "seq": seq}
        self.country_attrs: dict[str, dict] = {}
        for c in meta.find("Dimension[@Label='COUNTRY']").findall("Code"):
            attrs = {a.get("Category"): a.findtext("Value/Display") for a in c.findall("Attr")}
            attrs["name"] = c.findtext("Display")
            self.country_attrs[c.get("Label")] = attrs
        # name -> code lookups, used to join the CSV/JSON (names) with the XML (codes)
        self.name_to_code = {lab: {v: k for k, v in d["codes"].items()} for lab, d in self.dims.items()}
        self.region_order = sorted(self.dims["REGION"]["codes"], key=lambda c: self.dims["REGION"]["seq"][c])

    def _index_raw(self):
        """Keep the raw text of every record in each file, for the side-by-side view."""
        lines = self.text["csv"].splitlines()
        self.csv_header, self.csv_lines = lines[0], lines[1:]
        self.json_objs = [m.group(0) for m in re.finditer(r"\{[^{}]*\}", self.text["json"])]
        n2c = self.name_to_code
        self.json_by_key = {}
        for raw in self.json_objs:
            o = json.loads(raw)
            self.json_by_key[(n2c["GHO"][o["Indicator"]], int(o["Year"]),
                              n2c["COUNTRY"][o["Country"]], n2c["SEX"][o["Sex"]])] = raw
        self.xml_obs = [m.group(0) for m in re.finditer(r"<Observation\b.*?</Observation>", self.text["xml"], re.S)]
        self.xml_by_key = {}
        for raw in self.xml_obs:
            dims = dict(re.findall(r'<Dim Category="(\w+)" Code="([^"]*)"/>', raw))
            self.xml_by_key[(dims["GHO"], int(dims["YEAR"]), dims["COUNTRY"], dims["SEX"])] = raw

    def _build_tidy(self):
        raw = pd.read_csv(self.paths["csv"])
        self.raw_df = raw
        n2c = self.name_to_code
        t = pd.DataFrame({
            "gho": raw["Indicator"].map(n2c["GHO"]),
            "indicator": raw["Indicator"],
            "year": raw["Year"].astype(int),
            "iso3": raw["Country"].map(n2c["COUNTRY"]),
            "country": raw["Country"],
            "region_code": raw["WHO region"].map(n2c["REGION"]),
            "region": raw["WHO region"],
            "income_code": raw["World Bank income group"].map(n2c["WORLDBANKINCOMEGROUP"]),
            "income": raw["World Bank income group"],
            "sex_code": raw["Sex"].map(n2c["SEX"]),
            "sex": raw["Sex"],
            "value": raw["Numeric"].astype(float),
        })
        if t.isna().any().any():
            bad = t.columns[t.isna().any()].tolist()
            raise ValueError(f"Could not decode columns {bad} with the XML metadata")
        self.tidy = t
        self.years_by_indicator = {g: sorted(t.loc[t.gho == g, "year"].unique().tolist()) for g in INDICATOR_ORDER}

    # ------------------------------------------------------------- overview
    def health(self) -> dict:
        import fastapi
        return {
            "ok": True,
            "python": platform.python_version(),
            "pandas": pd.__version__,
            "fastapi": fastapi.__version__,
            "data_dir": str(self.dir),
            "default_encoding": self.default_encoding,
            "load_ms": self.load_ms,
        }

    def overview(self) -> dict:
        t = self.tidy
        files = []
        for k, p in self.paths.items():
            text = self.text[k]
            size = p.stat().st_size
            files.append({
                "format": k, "name": p.name, "bytes": size,
                "lines": text.count("\n") + (0 if text.endswith("\n") else 1),
                "records": {"csv": len(self.csv_lines), "json": len(self.json_objs), "xml": len(self.xml_obs)}[k],
                "bytes_per_record": round(size / len(t), 1),
            })
        xml_text = self.text["xml"]
        data_at = xml_text[: xml_text.find("<Data>")].count("\n") + 1
        return {
            "records": len(t),
            "countries": int(t.iso3.nunique()),
            "indicators": [{"code": g, "name": self.dims["GHO"]["codes"][g], "short": INDICATOR_SHORT[g],
                            "years": self.years_by_indicator[g]} for g in INDICATOR_ORDER],
            "years": sorted(t.year.unique().tolist()),
            "sexes": [{"code": s, "name": self.dims["SEX"]["codes"][s]} for s in SEX_ORDER],
            "regions": [{"code": r, "name": self.dims["REGION"]["codes"][r]} for r in self.region_order],
            "incomes": [{"code": i, "name": self.dims["WORLDBANKINCOMEGROUP"]["codes"][i]} for i in INCOME_ORDER],
            "countries_list": sorted(({"iso3": c, "name": a["name"], "region": a.get("WHO_REGION_CODE"),
                                       "income": a.get("WORLD_BANK_INCOME_GROUP_CODE")}
                                      for c, a in self.country_attrs.items()), key=lambda x: x["name"]),
            "files": files,
            "xml_metadata_lines": data_at - 1,
            "source": {"created": self.xml_root.get("Created"),
                       "asof": next((q.get("Value") for q in self.xml_root.findall("QueryParameter")
                                     if q.get("Name") == "asof"), None)},
        }

    def file_preview(self, fmt: str, start: int = 0, lines: int = 40) -> dict:
        if fmt not in FILES:
            raise KeyError(fmt)
        all_lines = self.text[fmt].splitlines()
        lines = max(1, min(lines, 400))
        start = max(0, min(start, len(all_lines) - 1))
        return {"format": fmt, "start": start, "total_lines": len(all_lines),
                "lines": [l[:400] for l in all_lines[start:start + lines]]}

    # ----------------------------------------------------- one record, 3 ways
    def record_keys(self) -> list:
        t = self.tidy
        return t[["gho", "year", "iso3", "sex_code"]].values.tolist()

    def rosetta(self, iso3: str | None = None, year: int | None = None, sex: str | None = None,
                gho: str | None = None, index: int | None = None) -> dict:
        """The same observation as it appears in the CSV, the JSON and the XML."""
        t = self.tidy
        if index is None:
            mask = pd.Series(True, index=t.index)
            if iso3:
                mask &= t.iso3 == iso3
            if year:
                mask &= t.year == int(year)
            if sex:
                mask &= t.sex_code == sex
            if gho:
                mask &= t.gho == gho
            hits = t.index[mask]
            if len(hits) == 0:
                raise KeyError("No observation for that country, year, sex and indicator")
            index = int(hits[0])
        if not 0 <= index < len(t):
            raise KeyError("Record index out of range")
        row = t.iloc[index]
        key = (row.gho, int(row.year), row.iso3, row.sex_code)
        xml_raw = self.xml_by_key[key]
        csv_line = self.csv_lines[index]
        json_obj = self.json_by_key[key]
        json_raw = "  " + json_obj
        json_raw = "\n".join(l[2:] if l.startswith("  ") else l for l in json_raw.split("\n"))
        fact_id = re.search(r'FactID="(\d+)"', xml_raw).group(1)
        return {
            "index": index,
            "line": index + 2,  # 1-based line in the CSV, after the header
            "fact_id": fact_id,
            "key": {"gho": row.gho, "year": int(row.year), "iso3": row.iso3, "sex": row.sex_code},
            "record": {k: _jsonable(v) for k, v in row.items()},
            "csv": {"header": self._seg_csv(self.csv_header, "label"), "row": self._seg_csv(csv_line, "value")},
            "json": self._seg_json(json_raw),
            "xml": self._seg_xml(xml_raw),
            "python": {
                "csv.reader": next(csv.reader([csv_line])),
                "json.loads": json.loads(json_obj),
                "ElementTree": self._xml_record(xml_raw),
            },
        }

    @staticmethod
    def _seg_csv(line: str, role: str) -> list:
        segs, pos = [], 0
        for i, m in enumerate(re.finditer(r'"(?:[^"]|"")*"', line)):
            if m.start() > pos:
                segs.append({"t": line[pos:m.start()]})
            segs.append({"t": m.group(0), "f": KEYS[i] if i < len(KEYS) else None, "r": role})
            pos = m.end()
        if pos < len(line):
            segs.append({"t": line[pos:]})
        return segs

    @staticmethod
    def _seg_json(raw: str) -> list:
        segs = []
        for line in raw.split("\n"):
            m = re.match(r'^(\s*)("([^"]+)")(:)(.*?)(,?)$', line)
            if m and m.group(3) in COL_KEY:
                f = COL_KEY[m.group(3)]
                segs += [{"t": m.group(1)}, {"t": m.group(2), "f": f, "r": "label"}, {"t": m.group(4)},
                         {"t": m.group(5), "f": f, "r": "value"}, {"t": m.group(6) + "\n"}]
            else:
                segs.append({"t": line + "\n"})
        segs[-1]["t"] = segs[-1]["t"].rstrip("\n")
        return segs

    @staticmethod
    def _seg_xml(raw: str) -> list:
        segs = []
        for line in raw.split("\n"):
            m = re.match(r'^(<Dim Category=")(\w+)(" Code=")([^"]*)("/>)$', line)
            v = re.match(r'^(<Value Numeric=")([^"]*)(">)$', line)
            d = re.match(r'^(<Display>)(.*)(</Display>)$', line)
            if m:
                f = XML_KEY.get(m.group(2))
                segs += [{"t": m.group(1)}, {"t": m.group(2), "f": f, "r": "label"}, {"t": m.group(3)},
                         {"t": m.group(4), "f": f, "r": "value"}, {"t": m.group(5) + "\n"}]
            elif v:
                segs += [{"t": v.group(1)}, {"t": v.group(2), "f": "numeric", "r": "value"}, {"t": v.group(3) + "\n"}]
            elif d:
                segs += [{"t": d.group(1)}, {"t": d.group(2), "f": "display", "r": "value"}, {"t": d.group(3) + "\n"}]
            else:
                segs.append({"t": line + "\n"})
        segs[-1]["t"] = segs[-1]["t"].rstrip("\n")
        return segs

    @staticmethod
    def _xml_record(raw: str) -> dict:
        """Exactly what import_xml_data.py builds for one <Observation>."""
        obs = ET.fromstring(raw)
        record = {}
        for item in obs:
            lookup_key = list(item.attrib.keys())[0]
            if lookup_key == "Numeric":
                record["NUMERIC"] = item.attrib["Numeric"]
            else:
                record[item.attrib[lookup_key]] = item.attrib["Code"]
        return record

    # ------------------------------------------------------------ scripts
    def scripts(self) -> list:
        out = []
        for name in SCRIPTS:
            p = self.dir / name
            src = p.read_text(encoding="utf-8") if p.exists() else ""
            guide = SCRIPT_GUIDE[name]
            lines = src.splitlines()
            notes, used = [], set()
            for snippet, text in guide["notes"]:
                for i, line in enumerate(lines):
                    if snippet in line and i not in used:
                        notes.append({"line": i + 1, "text": text})
                        used.add(i)
                        break
            out.append({"name": name, "title": guide["title"], "format": guide["format"],
                        "summary": guide["summary"], "source": src, "exists": p.exists(),
                        "notes": sorted(notes, key=lambda n: n["line"])})
        return out

    def run_script(self, name: str) -> dict:
        """Run one of the user's scripts for real and capture what it prints."""
        if name not in SCRIPTS:
            raise KeyError(name)
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"  # so printing never crashes; reading keeps the script's own encoding
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        t0 = time.perf_counter()
        try:
            p = subprocess.run([sys.executable, name], cwd=self.dir, capture_output=True,
                               timeout=120, env=env, creationflags=flags)
        except subprocess.TimeoutExpired:
            return {"name": name, "returncode": None, "elapsed_ms": _ms(t0), "timeout": True,
                    "stdout_head": [], "stderr": "Stopped after 120 seconds."}
        elapsed = _ms(t0)
        out = p.stdout.decode("utf-8", errors="replace")
        err = p.stderr.decode("utf-8", errors="replace")
        out_lines = out.splitlines()
        head = []
        for line in out_lines[:24]:
            if len(line) > 900:
                head.append({"text": line[:900], "more": len(line) - 900})
            else:
                head.append({"text": line, "more": 0})
        diagnosis = None
        if "Expected file path name or file-like object" in err and "stylesheet" in err:
            diagnosis = ("pandas 3 no longer accepts raw bytes for stylesheet=. "
                         "Change the call to pd.read_xml('data-text.xml', stylesheet=io.BytesIO(xsl), parser='lxml') "
                         "with import io at the top. The CSV and JSON parts above it ran fine.")
        mojibake = out.count("CÃ´te")
        return {
            "name": name, "returncode": p.returncode, "elapsed_ms": elapsed, "timeout": False,
            "stdout_bytes": len(p.stdout), "stdout_lines": len(out_lines),
            "stdout_head": head, "stdout_rest": max(0, len(out_lines) - len(head)),
            "stderr": "\n".join(err.splitlines()[-30:]), "diagnosis": diagnosis,
            "mojibake": mojibake, "python": sys.executable,
        }

    def inspect(self, method: str, n: int = 3) -> dict:
        """Parse a file in-process exactly like a script does and describe the Python objects."""
        n = max(1, min(n, 10))
        p = self.paths
        enc = self.default_encoding
        notes = []
        t0 = time.perf_counter()
        if method == "csv_reader":
            with open(p["csv"], encoding=enc, newline="") as f:
                rows = list(csv.reader(f))
            ms = _ms(t0)
            types = {_type_name(v) for r in rows for v in r}
            notes += [f"{len(rows):,} rows: the header plus {len(rows) - 1:,} records. Row 0 is the header, so data starts at rows[1].",
                      f"Every one of the {sum(len(r) for r in rows):,} values is {', '.join(sorted(types))}. Convert with int(row[2]) and float(row[8]) before doing maths."]
            sample = [{"kind": "list", "items": [{"v": v, "t": _type_name(v)} for v in r]} for r in rows[:n]]
            container, count = "list[str] per row", len(rows)
            text = " ".join(" ".join(r) for r in rows)
        elif method == "csv_dictreader":
            with open(p["csv"], encoding=enc, newline="") as f:
                rows = list(csv.DictReader(f))
            ms = _ms(t0)
            types = {_type_name(v) for r in rows for v in r.values()}
            empty = sum(1 for r in rows for v in r.values() if v == "")
            notes += [f"{len(rows):,} dicts. The header line became the keys, so it is not counted as a record.",
                      f"All values are {', '.join(sorted(types))}. {empty:,} of them are empty strings ('') from the Low, High and Comments columns."]
            sample = [{"kind": "dict", "items": [{"k": k, "v": v, "t": _type_name(v)} for k, v in r.items()]} for r in rows[:n]]
            container, count = "dict[str, str] per row", len(rows)
            text = " ".join(" ".join(r.values()) for r in rows)
        elif method == "json_loads":
            with open(p["json"], encoding=enc) as f:
                data = json.loads(f.read())
            ms = _ms(t0)
            by_key = {}
            for r in data:
                for k, v in r.items():
                    by_key.setdefault(k, set()).add(_type_name(v))
            typed = ", ".join(f"{k}: {'/'.join(sorted(v))}" for k, v in by_key.items() if v != {"str"})
            notes += [f"A list of {len(data):,} dicts, one per JSON object.",
                      f"JSON keeps types: {typed}. Everything else is str.",
                      "Low, High and Comments are '' in every record. JSON could have stored null, but the export wrote empty strings."]
            sample = [{"kind": "dict", "items": [{"k": k, "v": v, "t": _type_name(v)} for k, v in r.items()]} for r in data[:n]]
            container, count = "list[dict]", len(data)
            text = " ".join(str(r.get("Country")) for r in data)
        elif method == "xml_etree":
            tree = ET.parse(p["xml"])
            data = tree.getroot().find("Data")
            all_data = []
            for observation in data:
                record = {}
                for item in observation:
                    lookup_key = list(item.attrib.keys())[0]
                    if lookup_key == "Numeric":
                        record["NUMERIC"] = item.attrib["Numeric"]
                    else:
                        record[item.attrib[lookup_key]] = item.attrib["Code"]
                all_data.append(record)
            ms = _ms(t0)
            orders = {tuple(r.keys()) for r in all_data}
            notes += [f"A list of {len(all_data):,} dicts with 8 keys each: 7 dimensions plus NUMERIC.",
                      f"Countries, sexes, regions and income groups are codes (AND, BTSX, EUR, WB_HI). Decode them with the {len(self.dims)} <Dimension> tables in <Metadata>.",
                      f"Key order changes from record to record ({len(orders):,} different orders), because the XML lists the <Dim> tags in no fixed order.",
                      "NUMERIC is the string '77.00000', and the XML has no Low, High or Comments at all."]
            sample = [{"kind": "dict", "items": [{"k": k, "v": v, "t": _type_name(v)} for k, v in r.items()]} for r in all_data[:n]]
            container, count = "list[dict]", len(all_data)
            text = ""
        elif method in ("pandas_csv", "pandas_json", "pandas_xml"):
            if method == "pandas_csv":
                df = pd.read_csv(p["csv"])
            elif method == "pandas_json":
                df = pd.read_json(p["json"])
            else:
                xsl = _pandas_xsl()
                df = pd.read_xml(p["xml"], stylesheet=io.BytesIO(xsl), parser="lxml")
            ms = _ms(t0)
            cols = []
            for c in df.columns:
                s = df[c]
                cols.append({"name": str(c), "dtype": str(s.dtype), "nulls": int(s.isna().sum()),
                             "empty": int((s.astype(str) == "").sum()) if s.dtype == object or str(s.dtype) == "str" else 0,
                             "unique": int(s.nunique(dropna=True))})
            rows = [[_jsonable(v) for v in r] for r in df.head(n).itertuples(index=False)]
            if method == "pandas_csv":
                notes += ["pd.read_csv decodes UTF-8 by default, so Côte d'Ivoire is spelled correctly.",
                          "Year and Display Value become int64, Numeric float64. Low, High and Comments are completely empty, so pandas makes them float64 full of NaN."]
            elif method == "pandas_json":
                notes += ["Same 4,656 × 12 table as the CSV, but Numeric is int64 (every value is whole) and Low/High/Comments are empty strings instead of NaN.",
                          "So df_csv.equals(df_json) is False even though the data is the same."]
            else:
                notes += ["The script's own call fails on pandas 3.x. This run uses the fix: stylesheet=io.BytesIO(xsl).",
                          "The columns come out in the order of the first <Observation>, with codes (AND, BTSX) instead of names, and only 8 columns."]
            sample = [{"kind": "frame", "columns": cols, "rows": rows,
                       "memory_kb": round(float(df.memory_usage(deep=True).sum()) / 1024, 1)}]
            container, count = f"DataFrame {df.shape[0]:,} × {df.shape[1]}", len(df)
            text = " ".join(map(str, df.get("Country", pd.Series(dtype=str)).tolist()))
        else:
            raise KeyError(method)
        if "Ã´" in text:
            notes.append(f"Côte d'Ivoire is read as 'CÃ´te d'Ivoire' in {text.count('Ã´'):,} places. The file is UTF-8 but open() used this PC's default ({enc}). Fix: open(..., encoding='utf-8').")
        return {"method": method, "container": container, "count": count, "elapsed_ms": ms,
                "sample": sample, "notes": notes, "encoding": enc}

    # --------------------------------------------------------------- verify
    def verify(self) -> dict:
        """Read all three files independently and prove they hold the same data."""
        steps = []
        n2c = self.name_to_code

        t0 = time.perf_counter()
        with open(self.paths["csv"], encoding="utf-8", newline="") as f:
            csv_rows = list(csv.DictReader(f))
        steps.append({"id": "csv", "label": "Read CSV", "ms": _ms(t0),
                      "detail": f"{len(csv_rows):,} rows with csv.DictReader (UTF-8)"})

        t0 = time.perf_counter()
        with open(self.paths["json"], encoding="utf-8") as f:
            json_rows = json.load(f)
        steps.append({"id": "json", "label": "Read JSON", "ms": _ms(t0),
                      "detail": f"{len(json_rows):,} objects with json.load"})

        t0 = time.perf_counter()
        data = ET.parse(self.paths["xml"]).getroot().find("Data")
        xml_rows = []
        for obs in data:
            rec = {d.get("Category"): d.get("Code") for d in obs.findall("Dim")}
            rec["NUMERIC"] = obs.find("Value").get("Numeric")
            xml_rows.append(rec)
        steps.append({"id": "xml", "label": "Read XML", "ms": _ms(t0),
                      "detail": f"{len(xml_rows):,} <Observation> elements with ElementTree"})

        t0 = time.perf_counter()
        n_codes = sum(len(d["codes"]) for d in self.dims.values())
        decoded = []
        for r in xml_rows:
            decoded.append({lab: self.dims[lab]["codes"][code] for lab, code in r.items() if lab in self.dims} | {"NUMERIC": r["NUMERIC"]})
        steps.append({"id": "decode", "label": "Decode XML codes", "ms": _ms(t0),
                      "detail": f"{len(self.dims)} code tables, {n_codes} codes from <Metadata> (AND → Andorra, BTSX → Both sexes)"})

        t0 = time.perf_counter()

        def norm_named(r):
            key = (n2c["GHO"][r["Indicator"]], int(r["Year"]), n2c["COUNTRY"][r["Country"]], n2c["SEX"][r["Sex"]])
            val = (n2c["REGION"][r["WHO region"]], n2c["WORLDBANKINCOMEGROUP"][r["World Bank income group"]],
                   float(r["Numeric"]), int(r["Display Value"]))
            return key, val

        a = dict(norm_named(r) for r in csv_rows)
        b = dict(norm_named(r) for r in json_rows)
        c = {}
        for r, obs in zip(xml_rows, data):
            key = (r["GHO"], int(r["YEAR"]), r["COUNTRY"], r["SEX"])
            c[key] = (r["REGION"], r["WORLDBANKINCOMEGROUP"], float(r["NUMERIC"]), int(obs.findtext("Value/Display")))
        steps.append({"id": "normalise", "label": "Normalise", "ms": _ms(t0),
                      "detail": "Names → codes, Year → int, Numeric → float, one key per indicator + year + country + sex"})

        t0 = time.perf_counter()

        def compare(x, y):
            shared = x.keys() & y.keys()
            diff = [k for k in shared if x[k] != y[k]]
            return {"shared": len(shared), "only_left": len(x.keys() - y.keys()),
                    "only_right": len(y.keys() - x.keys()), "different": len(diff),
                    "identical": len(shared) - len(diff)}

        cmp_cj, cmp_cx = compare(a, b), compare(a, c)
        same_order = [norm_named(r)[0] for r in csv_rows] == [norm_named(r)[0] for r in json_rows]
        steps.append({"id": "compare", "label": "Compare", "ms": _ms(t0),
                      "detail": f"CSV vs JSON: {cmp_cj['identical']:,} identical · CSV vs XML: {cmp_cx['identical']:,} identical"})

        total = len(a)
        agree = cmp_cj["identical"] == total == cmp_cx["identical"] and not (
            cmp_cj["only_right"] or cmp_cx["only_right"])
        return {
            "steps": steps, "records": total, "agree": agree,
            "csv_vs_json": cmp_cj, "csv_vs_xml": cmp_cx,
            "same_row_order_csv_json": same_order,
            "xml_has_fact_ids": True,
            "matrix": self._representation_matrix(),
        }

    def _representation_matrix(self) -> dict:
        """How each reader hands back the same five fields of record 1."""
        enc = self.default_encoding
        with open(self.paths["csv"], encoding=enc, newline="") as f:
            rd = csv.reader(f)
            header = next(rd)
            first = next(rd)
        with open(self.paths["csv"], encoding=enc, newline="") as f:
            dr = next(csv.DictReader(f))
        js = json.loads(self.json_objs[0])
        xr = self._xml_record(self.xml_obs[0])
        pc = self.raw_df.iloc[0]
        pj = pd.read_json(self.paths["json"]).iloc[0]
        fields = [("Year", "YEAR"), ("Country", "COUNTRY"), ("Sex", "SEX"), ("Numeric", "NUMERIC"), ("Low", None)]
        readers = ["csv.reader", "csv.DictReader", "json.loads", "ElementTree", "pd.read_csv", "pd.read_json"]
        rows = []
        for col, xkey in fields:
            cells = [
                first[header.index(col)], dr[col], js[col], xr.get(xkey) if xkey else None, pc[col], pj[col],
            ]
            out = []
            for i, v in enumerate(cells):
                if readers[i] == "ElementTree" and xkey is None:
                    out.append({"repr": "—", "type": "missing"})
                    continue
                tn = _type_name(v)
                if hasattr(v, "dtype"):
                    tn = str(v.dtype)
                r = "NaN" if tn in ("NaN",) or (isinstance(v, float) and v != v) else repr(_jsonable(v))
                if r == "NaN":
                    tn = "float (NaN)"
                out.append({"repr": r, "type": tn})
            rows.append({"field": col, "cells": out})
        return {"readers": readers, "rows": rows, "record": "Andorra · 1990 · Both sexes · life expectancy at birth"}

    # ------------------------------------------------------------- tidy
    def quality(self) -> dict:
        df = self.raw_df
        n = len(df)
        prof = []
        region_dep = int(df.groupby("Country")["WHO region"].nunique().max()) == 1
        income_dep = int(df.groupby("Country")["World Bank income group"].nunique().max()) == 1
        display_redundant = bool((df["Display Value"] == df["Numeric"].round()).all())
        for c in df.columns:
            s = df[c]
            nulls = int(s.isna().sum())
            uniq = int(s.nunique(dropna=True))
            example = next((v for v in s if not (isinstance(v, float) and v != v)), None)
            if nulls == n:
                verdict, reason = "drop", "Empty in every row"
            elif uniq == 1:
                verdict, reason = "drop", f"Same value in every row ('{example}')"
            elif c == "Display Value" and display_redundant:
                verdict, reason = "drop", "Always equals Numeric rounded, so it repeats information"
            elif c in ("Indicator", "Year", "Country", "Sex"):
                verdict, reason = "key", "Part of the key: indicator + year + country + sex is unique"
            elif c == "WHO region" and region_dep:
                verdict, reason = "keep", "One region per country: an attribute of Country"
            elif c == "World Bank income group" and income_dep:
                verdict, reason = "keep", "One income group per country: an attribute of Country"
            elif c == "Numeric":
                verdict, reason = "value", "The measurement, in years"
            else:
                verdict, reason = "keep", ""
            prof.append({"column": c, "dtype": str(s.dtype), "nulls": nulls, "unique": uniq,
                         "example": _jsonable(example), "verdict": verdict, "reason": reason})
        dupes = int(df.duplicated(["Indicator", "Year", "Country", "Sex"]).sum())
        before_kb = round(float(df.memory_usage(deep=True).sum()) / 1024, 1)
        tidy = self.tidy.copy()
        for col in ("gho", "indicator", "iso3", "country", "region_code", "region", "income_code", "income", "sex_code", "sex"):
            tidy[col] = tidy[col].astype("category")
        tidy["year"] = tidy["year"].astype("int16")
        tidy["value"] = tidy["value"].astype("float32")
        after_kb = round(float(tidy.memory_usage(deep=True).sum()) / 1024, 1)
        wide = self.wide()
        return {
            "rows": n, "columns": len(df.columns), "profile": prof, "duplicates": dupes,
            "steps": [
                {"label": "Drop empty columns", "detail": "Low, High, Comments", "shape": [n, 9]},
                {"label": "Drop constant column", "detail": "PUBLISH STATES is 'Published' everywhere", "shape": [n, 8]},
                {"label": "Drop repeated column", "detail": "Display Value = round(Numeric)", "shape": [n, 7]},
                {"label": "Add codes from the XML", "detail": "GHO, ISO3, region, income and sex codes joined on name", "shape": [n, 12]},
                {"label": "Use compact types", "detail": "Text → category, Year → int16, value → float32", "shape": [n, 12]},
            ],
            "memory_kb": {"before": before_kb, "after": after_kb},
            "wide": {"shape": [len(wide), len(wide.columns)],
                     "columns": list(wide.columns),
                     "missing": int(wide[INDICATOR_SHORT["WHOSIS_000002"]].isna().sum()),
                     "preview": [[_jsonable(v) for v in r] for r in wide.head(9).itertuples(index=False)]},
        }

    def wide(self) -> pd.DataFrame:
        t = self.tidy
        w = t.pivot_table(index=["country", "iso3", "region", "income", "year", "sex"],
                          columns="gho", values="value", aggfunc="first", observed=True).reset_index()
        w.columns.name = None
        w = w.rename(columns=INDICATOR_SHORT)
        order = ["country", "iso3", "region", "income", "year", "sex"] + [INDICATOR_SHORT[g] for g in INDICATOR_ORDER]
        sex_rank = {"Both sexes": 0, "Female": 1, "Male": 2}
        w = w[order].sort_values(["country", "year", "sex"], key=lambda s: s.map(sex_rank) if s.name == "sex" else s)
        return w.reset_index(drop=True)

    # ------------------------------------------------------------ explore
    def _check(self, gho: str, year: int, sex: str):
        if gho not in INDICATOR_SHORT:
            raise ValueError(f"Unknown indicator '{gho}'")
        if sex not in SEX_ORDER:
            raise ValueError(f"Unknown sex code '{sex}'")
        if year not in self.years_by_indicator[gho]:
            yrs = ", ".join(map(str, self.years_by_indicator[gho]))
            raise ValueError(f"{INDICATOR_SHORT[gho]} has no data for {year}. Pick {yrs}.")

    def slice(self, gho: str, year: int, sex: str, regions=None, incomes=None, q: str = "") -> pd.DataFrame:
        self._check(gho, year, sex)
        t = self.tidy
        s = t[(t.gho == gho) & (t.year == year) & (t.sex_code == sex)]
        if regions:
            s = s[s.region_code.isin(regions)]
        if incomes:
            s = s[s.income_code.isin(incomes)]
        if q:
            s = s[s.country.str.contains(q, case=False, regex=False) | s.iso3.str.contains(q, case=False, regex=False)]
        return s

    def explore(self, gho: str, year: int, sex: str, regions=None, incomes=None, q: str = "") -> dict:
        t0 = time.perf_counter()
        s = self.slice(gho, year, sex, regions, incomes, q)
        base = self.slice(gho, year, sex)  # unfiltered slice, for the heatmap and for context
        out = {"filters": {"gho": gho, "year": year, "sex": sex, "regions": regions or [], "incomes": incomes or [], "q": q},
               "indicator": INDICATOR_SHORT[gho], "count": len(s), "total": len(base)}
        if len(s):
            v = s.value
            imax, imin = v.idxmax(), v.idxmin()
            out["stats"] = {
                "mean": round(float(v.mean()), 2), "median": float(v.median()), "std": round(float(v.std(ddof=0)), 2),
                "min": {"value": float(v[imin]), "country": s.at[imin, "country"], "iso3": s.at[imin, "iso3"]},
                "max": {"value": float(v[imax]), "country": s.at[imax, "country"], "iso3": s.at[imax, "iso3"]},
                "global_mean": round(float(base.value.mean()), 2),
            }
            lo, hi = float(base.value.min()), float(base.value.max())
            width = 1 if hi - lo <= 20 else 2 if hi - lo <= 40 else 5
            start = int(lo // width * width)
            edges = list(range(start, int(hi) + width + 1, width))
            counts = pd.cut(v, bins=edges, right=False).value_counts(sort=False).tolist()
            base_counts = pd.cut(base.value, bins=edges, right=False).value_counts(sort=False).tolist()
            out["histogram"] = {"edges": edges, "counts": counts, "base": base_counts, "width": width}
        else:
            out["stats"] = None
            out["histogram"] = None
        rows = s.sort_values(["value", "country"], ascending=[False, True])
        out["rows"] = [{"country": r.country, "iso3": r.iso3, "region": r.region, "region_code": r.region_code,
                        "income": r.income, "income_code": r.income_code, "value": float(r.value)}
                       for r in rows.itertuples(index=False)]
        hm = base.groupby(["region_code", "income_code"], observed=True)["value"].agg(["mean", "count"]).reset_index()
        out["heatmap"] = {
            "regions": [{"code": r, "name": self.dims["REGION"]["codes"][r]} for r in self.region_order],
            "incomes": [{"code": i, "name": self.dims["WORLDBANKINCOMEGROUP"]["codes"][i]} for i in INCOME_ORDER],
            "cells": [{"region": r.region_code, "income": r.income_code, "mean": round(float(r.mean), 1),
                       "count": int(r.count)} for r in hm.itertuples(index=False)],
            "min": float(hm["mean"].min()), "max": float(hm["mean"].max()),
        }
        out["pandas"] = (f"df[(df.gho == '{gho}') & (df.year == {year}) & (df.sex_code == '{sex}')"
                         + (f" & df.region_code.isin({regions})" if regions else "")
                         + (f" & df.income_code.isin({incomes})" if incomes else "")
                         + (f" & df.country.str.contains('{q}', case=False)" if q else "") + "]")
        out["elapsed_ms"] = _ms(t0)
        return out

    def export(self, fmt: str, gho: str, year: int, sex: str, regions=None, incomes=None, q: str = "") -> tuple[str, str]:
        s = self.slice(gho, year, sex, regions, incomes, q)
        s = s.sort_values(["value", "country"], ascending=[False, True])
        cols = ["iso3", "country", "region", "income", "indicator", "year", "sex", "value"]
        s = s[cols]
        if fmt == "csv":
            return s.to_csv(index=False), "text/csv"
        if fmt == "json":
            return s.to_json(orient="records", indent=2, force_ascii=False), "application/json"
        raise ValueError("Format must be csv or json")

    def export_tidy(self, shape: str) -> str:
        if shape == "wide":
            return self.wide().to_csv(index=False)
        return self.tidy.to_csv(index=False)

    # ------------------------------------------------------------ countries
    def country(self, iso3: str) -> dict:
        iso3 = iso3.upper()
        if iso3 not in self.country_attrs:
            raise KeyError(iso3)
        a = self.country_attrs[iso3]
        t = self.tidy
        c = t[t.iso3 == iso3]
        series = {}
        for g in INDICATOR_ORDER:
            series[g] = {}
            for sx in SEX_ORDER:
                sub = c[(c.gho == g) & (c.sex_code == sx)].sort_values("year")
                series[g][sx] = [{"year": int(r.year), "value": float(r.value)} for r in sub.itertuples(index=False)]
        le = t[(t.gho == "WHOSIS_000001") & (t.year == 2012) & (t.sex_code == "BTSX")]
        ranked = le.sort_values("value", ascending=False).reset_index(drop=True)
        rank = int(ranked.index[ranked.iso3 == iso3][0]) + 1
        tied = int((le.value == float(le.loc[le.iso3 == iso3, "value"].iloc[0])).sum())
        return {
            "iso3": iso3, "name": a["name"],
            "meta": {
                "ISO2": a.get("ISO2"), "WHO region": a.get("WHO_REGION"),
                "Income group": a.get("WORLD_BANK_INCOME_GROUP"),
                "Land area (km²)": a.get("LAND_AREA_KMSQ_2012"),
                "Languages": a.get("LANGUAGES_EN_2012"),
                "Name in Spanish": a.get("SHORTNAMEES"), "Name in French": a.get("SHORTNAMEFR"),
            },
            "rank_2012": {"rank": rank, "of": len(le), "tied": tied},
            "series": series,
        }

    # ------------------------------------------------------------ insights
    def insights(self) -> dict:
        t = self.tidy
        le = t[(t.gho == "WHOSIS_000001") & (t.sex_code == "BTSX")]
        w = le.pivot_table(index=["iso3", "country"], columns="year", values="value", observed=True).reset_index()
        w["gain"] = w[2012] - w[1990]
        w = w.sort_values(["gain", "country"], ascending=[False, True])
        pick = lambda d: [{"iso3": r[0], "country": r[1], "y1990": float(r[2]), "y2000": float(r[3]),
                           "y2012": float(r[4]), "gain": float(r[5])} for r in d.itertuples(index=False)]
        gains, losses = pick(w.head(8)), pick(w.sort_values(["gain", "country"]).head(5))

        g = t[(t.gho == "WHOSIS_000001") & (t.year == 2012) & (t.sex_code != "BTSX")]
        gw = g.pivot_table(index=["iso3", "country"], columns="sex_code", values="value", observed=True).reset_index()
        gw["gap"] = gw["FMLE"] - gw["MLE"]
        gw = gw.sort_values(["gap", "country"], ascending=[False, True])
        gap_rows = lambda d: [{"iso3": r.iso3, "country": r.country, "female": float(r.FMLE), "male": float(r.MLE),
                               "gap": float(r.gap)} for r in d.itertuples(index=False)]
        men_longer = gw[gw.gap < 0]
        equal = gw[gw.gap == 0]

        h = t[(t.gho.isin(["WHOSIS_000001", "WHOSIS_000002"])) & (t.year == 2012) & (t.sex_code == "BTSX")]
        hw = h.pivot_table(index=["iso3", "region_code", "region"], columns="gho", values="value", observed=True).reset_index()
        hw["lost"] = hw["WHOSIS_000001"] - hw["WHOSIS_000002"]
        reg = hw.groupby(["region_code", "region"], observed=True).agg(
            le=("WHOSIS_000001", "mean"), hale=("WHOSIS_000002", "mean"), lost=("lost", "mean"), n=("iso3", "count")).reset_index()
        reg["order"] = reg.region_code.map({c: i for i, c in enumerate(self.region_order)})
        reg = reg.sort_values("le", ascending=False)

        inc = le.groupby(["income_code", "year"], observed=True)["value"].mean().reset_index()
        inc_series = [{"code": i, "name": self.dims["WORLDBANKINCOMEGROUP"]["codes"][i],
                       "points": [{"year": int(r.year), "value": round(float(r.value), 1)}
                                  for r in inc[inc.income_code == i].itertuples(index=False)]} for i in INCOME_ORDER]
        hi = {p["year"]: p["value"] for p in inc_series[-1]["points"]}
        lo = {p["year"]: p["value"] for p in inc_series[0]["points"]}
        return {
            "gains": gains, "losses": losses,
            "improved": int((w.gain > 0).sum()), "declined": int((w.gain < 0).sum()), "countries": len(w),
            "median_gain": float(w.gain.median()),
            "gap": {"top": gap_rows(gw.head(6)), "men_longer": gap_rows(men_longer.sort_values("gap")),
                    "equal": len(equal), "mean": round(float(gw.gap.mean()), 1), "median": float(gw.gap.median())},
            "healthy": [{"region": r.region, "code": r.region_code, "le": round(float(r.le), 1),
                         "hale": round(float(r.hale), 1), "lost": round(float(r.lost), 1), "n": int(r.n)}
                        for r in reg.itertuples(index=False)],
            "income": inc_series,
            "income_gap": {y: round(hi[y] - lo[y], 1) for y in hi},
        }


def _pandas_xsl() -> bytes:
    """The XSLT stylesheet from import_with_pandas.py."""
    return b"""<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">
  <xsl:output method="xml" indent="yes"/>
  <xsl:template match="/">
    <rows>
      <xsl:for-each select="//Data/Observation">
        <row>
          <xsl:for-each select="Dim">
            <xsl:element name="{@Category}"><xsl:value-of select="@Code"/></xsl:element>
          </xsl:for-each>
          <NUMERIC><xsl:value-of select="Value/@Numeric"/></NUMERIC>
        </row>
      </xsl:for-each>
    </rows>
  </xsl:template>
</xsl:stylesheet>"""
