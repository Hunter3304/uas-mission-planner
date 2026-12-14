"""Validate the preserved report and evidence without loading research inputs."""
from pathlib import Path
import ast
import csv
import hashlib
import json
import re

root = Path(__file__).resolve().parent.parent
evidence = root / "phase2"
audit = root / "PLATFORM_CODE_AUDIT.md"
def read(name):
    return json.loads((evidence / name).read_bytes())

def sha(data):
    return hashlib.sha256(data).hexdigest()

text = audit.read_bytes()
lines = text.splitlines(keepends=True)
restored = b"".join(row for row in lines if not row.startswith(b"**Phase 2 update,"))
restored = restored[:restored.index(b"Independent inspection and controlled verification")+len(b"Independent inspection and controlled verification")] + (b"\r\n" if b"\r\n" in restored[:130] else b"\n")*2 + restored[restored.index(b"## Executive summary"):]
restored = restored[:restored.index(b"## Consolidated A1")] + (root / "phase1/impact-matrix.md").read_bytes() + restored[restored.index(b"## Evidence log"):]
assert sha(restored) == "ab8e753edb0008d612583aeec90ffdc7822029b9b752adb0bd9221092ed9c1c7"
records = [row.decode().split("|")[1:-1] for row in lines if re.match(rb"^\| F\d\d \|", row)]
assert [row[0].strip() for row in records] == [f"F{i:02}" for i in range(1, 15)]
for row in records:
    assert len(row) == 13
    for value in row[4:11]:
        assert value.strip().split(",")[0] in ("Yes", "No", "Potentially", "Not applicable", "Not yet verified")
for f in root.rglob("*.py"):
    ast.parse(f.read_text(encoding="utf-8-sig"))
for f in (audit, evidence/"RECEIPT.md", evidence/"README.md"):
    for href in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", f.read_text(encoding="utf-8-sig")):
        if href.startswith(("phase1/", "phase2/", "../")) or f!=audit:
            assert (f.parent/href).is_file(), href
r = read("topology.json")
with (evidence/"path_events.csv").open(newline="", encoding="utf-8") as f:
    ids = {x["path_id"] for x in csv.DictReader(f)}
assert len(ids) == r["events"]["direct_union"]["paths"] == 431
assert sha("\n".join(sorted(ids)).encode()) == r["events"]["direct_union"]["path_set_sha256"]
assert r["k6_sensitive"]["paths"] == 34 and not r["k6_outdoor_cells_on_A2"]
assert r["merged_count"] == 8 and r["split_count"] == 285
assert sum(len(v["k20"]) for v in r["local_links"].values()) == 21
assert sum(len(v["k6"]) for v in r["local_links"].values()) == 5
x = read("crosscheck.json")
assert x["paths"] == len(ids) and x["max_exit_error_m"] < 1e-7 and x["max_density_error"] == 0
assert x["k6_uncertain"] == 4 and x["k20_uncertain"] == 30
h = read("horizon.json")
assert len(h["runs"]) == 2 and len(h["replay"]["routes_s"]) == 6
for v in h["synthetic"].values():
    assert v["explicit_status"] == "success" and v["validation"] and v["recheck"] == "blocked"
    assert v["automatic_status"] != "success"
s = read("scores.json")
assert s["override_vs_inline"] == [0,0] and s["hypothetical_copy"]["changed"] == 79059
assert s["benchmark"]["max_flow_error"] < 1e-9
o = read("office.json")
assert o["synthetic_no"] == ["work"] and not o["synthetic_without"]
assert not any(o[k] for k in ("pbf_negative","gpkg_negative","work_predicate_disagreements","frozen_negative","facility_negative"))
assert o["verified_path_scores_and_purposes"] == 206601 and o["frozen_features"] == 19840
receipts = read("receipts.json")
assert len(receipts["sources"]["study"]["files"]) == 70
assert len(receipts["sources"]["terrain"]["files"]) == 120
assert [k for k,v in receipts["artifacts"].items() if v["unavailable"]] == ["D3"]
assert h["replay"]["exposure"] == receipts["artifacts"]["E-B2-selected-v1.1_7e82c95d"]["version"]
for line in (evidence/"SHA256SUMS").read_text().splitlines():
    expected, name = line.split("  ", 1)
    assert sha((root/name).read_bytes()) == expected, name
print("Phase 1 restored exactly in memory. All 14 matrix rows, evidence checks and listed SHA-256 values passed.")
