#!/usr/bin/env python3
"""Build data/processed/sales.db from the cleaned rows (P49).

Runs src/transform.py (the Python twin of the Power Query steps),
loads sales_clean + quarantine into a temp SQLite database built
from data/schema.sql, verifies row counts, then swaps it in.
The .db is a local artefact, rebuildable from scripts -- it is
NOT stored in the repo.

Run: python3 src/build_db.py
"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from transform import clean_all  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "processed" / "sales.db"


def main():
    try:
        clean, quarantine, audit = clean_all()
    except ValueError as e:
        print(f"FAIL: {e}", file=sys.stderr)
        raise SystemExit(1)
    if not clean:
        # Never replace a good database with an empty one because
        # the new input was broken: fail loudly, keep the old DB.
        print("FAIL: no clean rows -- every row was quarantined or "
              "dropped; existing database left untouched.",
              file=sys.stderr)
        raise SystemExit(1)
    DB.parent.mkdir(parents=True, exist_ok=True)
    tmp = DB.with_suffix(".tmp.db")
    if tmp.exists():
        tmp.unlink()
    con = sqlite3.connect(tmp)
    try:
        con.executescript((ROOT / "data" / "schema.sql").read_text(encoding="utf-8"))
        con.executemany(
            "INSERT INTO sales_clean VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            [(r["order_id"], r["sale_date"], r["month"], r["product"],
              r["category"], r["channel"], r["qty"], r["unit_price_pkr"],
              r["amount_pkr"], r["is_return"], r["source_file"]) for r in clean])
        con.executemany(
            "INSERT INTO quarantine VALUES (?,?,?,?,?,?,?,?,?,?)",
            [(q.get("order_id", ""), q.get("sale_date", ""), q.get("product", ""),
              q.get("category", ""), q.get("channel", ""), q.get("qty", ""),
              q.get("unit_price", ""), q.get("amount", ""), q["source_file"],
              q["reason"]) for q in quarantine])
        con.commit()
        n_clean = con.execute("SELECT COUNT(*) FROM sales_clean").fetchone()[0]
        n_quar = con.execute("SELECT COUNT(*) FROM quarantine").fetchone()[0]
        assert n_clean == len(clean), (n_clean, len(clean))
        assert n_quar == len(quarantine), (n_quar, len(quarantine))
    except Exception as e:
        con.close()
        tmp.unlink(missing_ok=True)
        print(f"FAIL: database build failed, existing database "
              f"left untouched: {e}", file=sys.stderr)
        raise SystemExit(1)
    con.close()
    tmp.replace(DB)
    print(f"built {DB.relative_to(ROOT)}: {n_clean} clean rows, "
          f"{n_quar} quarantined, audit={dict(audit)}")


if __name__ == "__main__":
    main()
