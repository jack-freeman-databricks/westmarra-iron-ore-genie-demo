"""Verify rendered documents: PDFs open with extractable text, key plan numbers match the JSON,
volume file counts, Drive manifest summary.  Usage: python3 docs/verify_docs.py"""
from __future__ import annotations

import json
import sys
import re
import subprocess
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config as C  # noqa: E402

import pypdf

ROOT = Path(__file__).resolve().parent.parent
PDF = ROOT / "output" / "docs" / "iop" / "pdf"
PLANS = ROOT / "output" / "plans"
VOL = f"dbfs:{C.IOP_VOLUME}"
PROFILE = C.PROFILE


def text(p: Path) -> tuple[int, str]:
    r = pypdf.PdfReader(str(p))
    return len(r.pages), re.sub(r"\s+", " ", " ".join(pg.extract_text() or "" for pg in r.pages))


def main():
    plans = sorted(PLANS.glob("IOP-*.json"))
    pdfs = sorted(PDF.glob("IOP-*.pdf"))
    missing = {p.stem for p in plans} - {p.stem for p in pdfs}
    stale = {p.stem for p in pdfs} - {p.stem for p in plans}
    pages, bad = Counter(), []
    for p in pdfs:
        n, t = text(p)
        pages[n] += 1
        if len(t) < 800 or not (3 <= n <= 6) or "Westmarra Iron | 24h Integrated Operations Plan" not in t:
            bad.append((p.name, n, len(t)))
    print(f"IOP PDFs: {len(pdfs)} for {len(plans)} plans; missing={sorted(missing)} stale={sorted(stale)}; page counts {dict(pages)}; failures {bad}")
    for d in sorted((ROOT / "output" / "docs" / "drive").glob("*.pdf")):
        n, t = text(d)
        assert len(t) > 400, d
    print(f"meeting/incident PDFs readable: {len(list((ROOT / 'output' / 'docs' / 'drive').glob('*.pdf')))}")
    for pid in ["IOP-20261014-RevA", "IOP-20261013-RevC", "IOP-20261109-RevB"]:
        p = json.loads((PLANS / f"{pid}.json").read_text())
        _, t = text(PDF / f"{pid}.pdf")
        s = p["summary"]
        checks = {
            "plan_id": p["plan_id"] in t,
            "planned_rom_t": f"{s['planned_rom_t']:,.0f}" in t,
            "planned_product_t": f"{s['planned_product_t']:,.0f}" in t,
            "planned_railed_t": f"{s['planned_railed_t']:,.0f}" in t,
            "planned_trains": f"Planned trains (Train Slots) {s['planned_trains']}" in t,
            "rakes_available": f"Rakes available {s['rakes_available']}" in t,
            "train_slots": all(x["train_no"] in t for x in p["rail"]),
            "risk_notes": all(re.sub(r"\s+", " ", r["note"])[:60] in t for r in p["risks"]),
            "stacks": all(x["port_stack_id"] in t for x in p["port"]["stacks"]),
            "vessels": all(x["vessel_name"] in t for x in p["vessels"]),
            "signoff": p["prepared_by"] in t and p["approved_by"] in t,
        }
        print(f"  spot-check {pid}: {'PASS' if all(checks.values()) else 'FAIL'} {[k for k, v in checks.items() if not v]}")
    for sub in ["iop/2026-09", "iop/2026-10", "iop/2026-11", "meetings"]:
        r = subprocess.run(["databricks", "--profile", PROFILE, "fs", "ls", f"{VOL}/{sub}"], capture_output=True, text=True)
        names = [x for x in r.stdout.split() if x.endswith(".pdf")]
        print(f"  volume {sub}: {len(names)} files")
    man = ROOT / "docs" / "drive_manifest.json"
    if man.exists():
        m = json.loads(man.read_text())
        c = Counter((i["folder"].split("/")[0], i["mime_type"].split(".")[-1].split("/")[-1]) for i in m["items"])
        names = Counter(i["name"] for i in m["items"])
        print(f"  drive root {m['root']['url']}; items {len(m['items'])}; duplicates {[k for k, v in names.items() if v > 1]}")
        for k, v in sorted(c.items()):
            print(f"    {k[0]:28s} {k[1]:20s} {v}")


if __name__ == "__main__":
    main()
