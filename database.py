"""
database.py
SQLite persistence layer with backward-compatible schema migration and historical comparison.
"""

import json
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import config
from models import AuditSummary, PageData, SEOIssue


class AuditDatabase:
    def __init__(self, db_path: str = config.DB_FILENAME):
        self.db_path = Path(db_path).resolve()
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _ensure_column(self, conn: sqlite3.Connection, table: str, column: str, col_def: str) -> None:
        existing = [row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()]
        if column not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def};")

    def _init_db(self) -> None:
        with self._get_connection() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS audits (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    target_url TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    pages_crawled INTEGER NOT NULL,
                    total_issues INTEGER NOT NULL,
                    critical_count INTEGER NOT NULL,
                    high_count INTEGER NOT NULL,
                    medium_count INTEGER NOT NULL,
                    low_count INTEGER NOT NULL,
                    overall_score REAL NOT NULL,
                    category_scores_json TEXT NOT NULL,
                    deductions_json TEXT DEFAULT '[]',
                    robots_txt_exists INTEGER NOT NULL,
                    robots_txt_content TEXT DEFAULT '',
                    sitemap_xml_exists INTEGER NOT NULL,
                    sitemap_urls_count INTEGER DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS crawled_pages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    audit_id INTEGER NOT NULL,
                    url TEXT NOT NULL,
                    final_url TEXT NOT NULL,
                    status_code INTEGER NOT NULL,
                    depth INTEGER NOT NULL,
                    response_time_ms REAL NOT NULL,
                    is_https INTEGER NOT NULL,
                    title TEXT,
                    meta_description TEXT,
                    h1_count INTEGER NOT NULL,
                    h2_count INTEGER DEFAULT 0,
                    h3_count INTEGER DEFAULT 0,
                    word_count INTEGER NOT NULL,
                    total_images INTEGER DEFAULT 0,
                    missing_alt_count INTEGER NOT NULL,
                    oversized_images_count INTEGER DEFAULT 0,
                    internal_links_count INTEGER NOT NULL,
                    external_links_count INTEGER NOT NULL,
                    inbound_internal_count INTEGER DEFAULT 0,
                    in_sitemap INTEGER DEFAULT 0,
                    canonical_url TEXT,
                    meta_robots TEXT,
                    FOREIGN KEY (audit_id) REFERENCES audits(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS seo_issues (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    audit_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    affected_url TEXT NOT NULL,
                    category TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    description TEXT NOT NULL,
                    recommendation TEXT NOT NULL,
                    FOREIGN KEY (audit_id) REFERENCES audits(id) ON DELETE CASCADE
                );
                """
            )
            # Safe schema upgrades if upgrading from Part 1/2 SQLite database
            self._ensure_column(conn, "audits", "deductions_json", "TEXT DEFAULT '[]'")
            self._ensure_column(conn, "audits", "robots_txt_content", "TEXT DEFAULT ''")
            self._ensure_column(conn, "audits", "sitemap_urls_count", "INTEGER DEFAULT 0")
            self._ensure_column(conn, "crawled_pages", "h2_count", "INTEGER DEFAULT 0")
            self._ensure_column(conn, "crawled_pages", "h3_count", "INTEGER DEFAULT 0")
            self._ensure_column(conn, "crawled_pages", "total_images", "INTEGER DEFAULT 0")
            self._ensure_column(conn, "crawled_pages", "oversized_images_count", "INTEGER DEFAULT 0")
            self._ensure_column(conn, "crawled_pages", "inbound_internal_count", "INTEGER DEFAULT 0")
            self._ensure_column(conn, "crawled_pages", "in_sitemap", "INTEGER DEFAULT 0")

    def save_audit(
        self,
        summary: AuditSummary,
        pages: Dict[str, PageData],
        issues: List[SEOIssue],
    ) -> int:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO audits (
                    target_url, domain, timestamp, pages_crawled, total_issues,
                    critical_count, high_count, medium_count, low_count,
                    overall_score, category_scores_json, deductions_json,
                    robots_txt_exists, robots_txt_content, sitemap_xml_exists, sitemap_urls_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    summary.target_url,
                    summary.domain,
                    summary.timestamp,
                    summary.pages_crawled,
                    summary.total_issues,
                    summary.critical_count,
                    summary.high_count,
                    summary.medium_count,
                    summary.low_count,
                    summary.overall_score,
                    json.dumps(summary.category_scores),
                    json.dumps(summary.deductions),
                    int(summary.robots_txt_exists),
                    summary.robots_txt_content,
                    int(summary.sitemap_xml_exists),
                    summary.sitemap_urls_count,
                ),
            )
            audit_id = cursor.lastrowid
            summary.audit_id = audit_id

            page_rows = [
                (
                    audit_id,
                    p.url,
                    p.final_url,
                    p.status_code,
                    p.depth,
                    p.response_time_ms,
                    int(p.is_https),
                    p.title,
                    p.meta_description,
                    len(p.h1_tags),
                    len(p.h2_tags),
                    len(p.h3_tags),
                    p.word_count,
                    p.total_images,
                    len(p.missing_alt_images),
                    len(p.oversized_images),
                    len(p.internal_links),
                    len(p.external_links),
                    p.inbound_internal_count,
                    int(p.in_sitemap),
                    p.canonical_url,
                    p.meta_robots,
                )
                for p in pages.values()
            ]
            cursor.executemany(
                """
                INSERT INTO crawled_pages (
                    audit_id, url, final_url, status_code, depth, response_time_ms,
                    is_https, title, meta_description, h1_count, h2_count, h3_count,
                    word_count, total_images, missing_alt_count, oversized_images_count,
                    internal_links_count, external_links_count, inbound_internal_count,
                    in_sitemap, canonical_url, meta_robots
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                page_rows,
            )

            issue_rows = [
                (
                    audit_id,
                    i.title,
                    i.affected_url,
                    i.category,
                    i.severity,
                    i.description,
                    i.recommendation,
                )
                for i in issues
            ]
            cursor.executemany(
                """
                INSERT INTO seo_issues (
                    audit_id, title, affected_url, category, severity, description, recommendation
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                issue_rows,
            )

            return audit_id

    def get_all_audits(self) -> List[Dict]:
        with self._get_connection() as conn:
            rows = conn.execute("SELECT * FROM audits ORDER BY id DESC").fetchall()
            results = []
            for r in rows:
                item = dict(r)
                item["category_scores"] = json.loads(item["category_scores_json"])
                item["deductions"] = json.loads(item.get("deductions_json") or "[]")
                results.append(item)
            return results

    def get_audit_details(self, audit_id: int) -> Optional[Tuple[Dict, List[Dict], List[Dict]]]:
        with self._get_connection() as conn:
            audit_row = conn.execute("SELECT * FROM audits WHERE id = ?", (audit_id,)).fetchone()
            if not audit_row:
                return None

            audit_dict = dict(audit_row)
            audit_dict["category_scores"] = json.loads(audit_dict["category_scores_json"])
            audit_dict["deductions"] = json.loads(audit_dict.get("deductions_json") or "[]")

            pages = [
                dict(r)
                for r in conn.execute("SELECT * FROM crawled_pages WHERE audit_id = ?", (audit_id,)).fetchall()
            ]
            issues = [
                dict(r)
                for r in conn.execute("SELECT * FROM seo_issues WHERE audit_id = ?", (audit_id,)).fetchall()
            ]
            return audit_dict, pages, issues

    def delete_audit(self, audit_id: int) -> None:
        with self._get_connection() as conn:
            conn.execute("DELETE FROM audits WHERE id = ?", (audit_id,))