import json
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO_NOW = "2026-01-15T12:00:00Z"
CORPUS_VERSION = "synthetic-v2"
CORPUS_DIR = ROOT / 'fixtures/v2'


class Store:
    """Read-only tools; tenant identity is supplied by the server, never the model."""

    def __init__(self):
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("CREATE TABLE orders(org, order_id, status, promised_date, updated_at)")
        for row in json.loads((CORPUS_DIR / "orders.json").read_text()):
            self.db.execute("INSERT INTO orders VALUES (:org,:order_id,:status,:promised_date,:updated_at)", row)
        # Fails at startup if this Python's SQLite lacks FTS5.
        self.db.execute("CREATE VIRTUAL TABLE policies USING fts5(id UNINDEXED, text, keywords)")
        self.policies = {p["id"]: p for p in json.loads((CORPUS_DIR / "policies.json").read_text())}
        for p in self.policies.values():
            self.db.execute("INSERT INTO policies VALUES (?,?,?)", (p["id"], p["text"], p["keywords"]))

    def get_order(self, order_id: str, org: str = "demo-a") -> dict:
        row = self.db.execute(
            "SELECT order_id,status,promised_date,updated_at FROM orders WHERE org=? AND order_id=?",
            (org, order_id),
        ).fetchone()
        return {"status": "found", "order": dict(row)} if row else {"status": "not_found"}

    def search_policy(self, query: str) -> list[dict]:
        tokens = sorted(set(re.findall(r"[a-z0-9]+", query.lower())))
        if not tokens:
            return []
        expression = " OR ".join('"' + t + '"' for t in tokens)
        rows = self.db.execute(
            "SELECT id FROM policies WHERE policies MATCH ? ORDER BY bm25(policies), id LIMIT 3", (expression,)
        ).fetchall()
        return [dict(self.policies[r["id"]]) for r in rows]
