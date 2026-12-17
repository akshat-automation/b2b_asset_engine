import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, List, Tuple

ROOT_DIR = Path(__file__).resolve().parents[1]
DB_PATH = ROOT_DIR / "data" / "pipeline.db"


@contextmanager
def get_conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tools (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                asset_name TEXT NOT NULL,
                ft_url TEXT NOT NULL UNIQUE,
                direct_url TEXT,
                category TEXT NOT NULL,
                one_line_hook TEXT,
                detailed_description TEXT,
                pricing_model TEXT,
                primary_use_case TEXT,
                automation_level TEXT,
                airtable_record_id TEXT,
                status TEXT NOT NULL DEFAULT 'SCRAPED',
                error_message TEXT,
                retry_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now'))
            );
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_tools_status ON tools(status);"
        )


def normalize_name(name: str) -> str:
    clean = name.strip().lower()
    for suffix in (" ai", ".ai", ".io", ".co", ".app"):
        if clean.endswith(suffix):
            clean = clean[: -len(suffix)].strip()
    return clean


def insert_scraped_tool(asset_name: str, ft_url: str, category: str) -> bool:
    clean_name = asset_name.strip()
    if not clean_name:
        return False

    norm_new = normalize_name(clean_name)

    with get_conn() as conn:
        existing_rows = conn.execute("SELECT asset_name, ft_url FROM tools").fetchall()
        for r in existing_rows:
            if r["ft_url"] == ft_url or normalize_name(r["asset_name"]) == norm_new:
                return False

        conn.execute(
            """
            INSERT INTO tools (asset_name, ft_url, category, status)
            VALUES (?, ?, ?, 'SCRAPED')
            """,
            (clean_name, ft_url, category),
        )
        return True

def get_pending_for_web(max_retries: int = 3) -> List[sqlite3.Row]:
    with get_conn() as conn:
        return conn.execute(
            """
            SELECT * FROM tools
            WHERE status = 'SCRAPED' AND retry_count < ?
            ORDER BY id ASC
            """,
            (max_retries,),
        ).fetchall()


def mark_web_enriched(
    tool_id: int,
    direct_url: str,
    hook: str,
    description: str,
    pricing: str,
) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE tools
            SET direct_url = ?,
                one_line_hook = ?,
                detailed_description = ?,
                pricing_model = ?,
                status = 'WEB_ENRICHED',
                error_message = NULL,
                updated_at = datetime('now')
            WHERE id = ?
            """,
            (direct_url, hook, description, pricing, tool_id),
        )


def get_pending_for_ai(max_retries: int = 3) -> List[sqlite3.Row]:
    with get_conn() as conn:
        return conn.execute(
            """
            SELECT * FROM tools
            WHERE status = 'WEB_ENRICHED'
              AND retry_count < ?
              AND (COALESCE(detailed_description, '') != '' OR COALESCE(one_line_hook, '') != '')
            ORDER BY id ASC
            """,
            (max_retries,),
        ).fetchall()


def mark_ai_enriched(
    tool_id: int,
    primary_use_case: str,
    automation_level: str,
) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE tools
            SET primary_use_case = ?,
                automation_level = ?,
                status = 'AI_ENRICHED',
                error_message = NULL,
                updated_at = datetime('now')
            WHERE id = ?
            """,
            (primary_use_case, automation_level, tool_id),
        )


def get_pending_for_sync() -> List[sqlite3.Row]:
    with get_conn() as conn:
        return conn.execute(
            """
            SELECT * FROM tools
            WHERE status = 'AI_ENRICHED'
            ORDER BY id ASC
            """
        ).fetchall()


def mark_synced(updates: List[Tuple[int, str]]) -> None:
    with get_conn() as conn:
        conn.executemany(
            """
            UPDATE tools
            SET airtable_record_id = ?,
                status = 'SYNCED',
                error_message = NULL,
                updated_at = datetime('now')
            WHERE id = ?
            """,
            [(rec_id, tool_id) for tool_id, rec_id in updates],
        )


def record_error(tool_id: int, error_msg: str) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE tools
            SET retry_count = retry_count + 1,
                error_message = ?,
                updated_at = datetime('now')
            WHERE id = ?
            """,
            (error_msg[:500], tool_id),
        )


def upsert_from_airtable(record: Dict) -> bool:
    fields = record.get("fields", {})
    name = (fields.get("Asset Name") or "").strip()
    if not name:
        return False

    rec_id = record["id"]
    direct_url = (fields.get("Direct URL") or "").strip()
    ft_url = (
        direct_url
        if "futuretools.io" in direct_url
        else f"https://www.futuretools.io/imported/{rec_id}"
    )

    with get_conn() as conn:
        exists = conn.execute(
            "SELECT 1 FROM tools WHERE airtable_record_id = ? OR LOWER(asset_name) = LOWER(?)",
            (rec_id, name),
        ).fetchone()
        if exists:
            return False

        conn.execute(
            """
            INSERT INTO tools (
                asset_name, ft_url, direct_url, category,
                one_line_hook, detailed_description, pricing_model,
                primary_use_case, automation_level, airtable_record_id, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'SYNCED')
            """,
            (
                name,
                ft_url,
                direct_url,
                fields.get("Category", "Real Estate Ops"),
                fields.get("One-Line Hook", ""),
                fields.get("Detailed Description", ""),
                fields.get("Pricing Model", ""),
                fields.get("Primary Use-Case", ""),
                fields.get("Automation Level", ""),
                rec_id,
            ),
        )
        return True

def mark_irrelevant(tool_id: int, reason: str) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE tools
            SET status = 'IRRELEVANT',
                error_message = ?,
                updated_at = datetime('now')
            WHERE id = ?
            """,
            (reason[:500], tool_id),
        )

def get_pipeline_stats() -> Dict[str, int]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT status, COUNT(*) as cnt FROM tools GROUP BY status"
        ).fetchall()
        return {row["status"]: row["cnt"] for row in rows}