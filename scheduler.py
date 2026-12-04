"""
scheduler.py
Automated background audit runner and recurring schedule manager.
"""

import threading
import time
from datetime import datetime, timedelta
from typing import Dict, Optional

import config
from crawler import SEOCrawler
from analyzer import SEOAnalyzer
from scorer import SEOScorer
from database import AuditDatabase


def execute_full_audit_pipeline(
    target_url: str,
    max_pages: int = config.DEFAULT_MAX_PAGES,
    max_depth: int = config.DEFAULT_MAX_DEPTH,
    crawl_delay: float = config.DEFAULT_CRAWL_DELAY,
    db: Optional[AuditDatabase] = None,
    progress_callback=None,
):
    """Runs crawl -> analyze -> score -> save in a single reusable pipeline."""
    database = db or AuditDatabase()
    crawler = SEOCrawler(
        base_url=target_url,
        max_pages=max_pages,
        max_depth=max_depth,
        crawl_delay=crawl_delay,
    )
    crawled_pages = crawler.crawl(progress_callback=progress_callback)
    if not crawled_pages:
        raise RuntimeError("Crawl returned 0 pages. Verify domain availability or robots.txt rules.")

    analyzer = SEOAnalyzer(
        pages=crawled_pages,
        external_statuses=crawler.external_link_statuses,
        robots_txt_exists=crawler.robots_txt_exists,
        sitemap_xml_exists=crawler.sitemap_xml_exists,
        root_url=crawler.root_url,
        robots_txt_content=crawler.robots_txt_content,
        sitemap_urls_count=len(crawler.sitemap_urls),
    )
    issues = analyzer.analyze()

    summary = SEOScorer.calculate_summary(
        target_url=crawler.base_url,
        pages=crawled_pages,
        issues=issues,
        robots_txt_exists=crawler.robots_txt_exists,
        sitemap_xml_exists=crawler.sitemap_xml_exists,
        robots_txt_content=crawler.robots_txt_content,
        sitemap_urls_count=len(crawler.sitemap_urls),
    )
    database.save_audit(summary, crawled_pages, issues)
    return summary, crawled_pages, issues


class AuditScheduler:
    """Thread-safe background scheduler for recurring automated SEO audits."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.active: bool = False
        self.target_url: str = ""
        self.interval_minutes: int = 60
        self.max_pages: int = 25
        self.max_depth: int = 2
        self.next_run: Optional[str] = None
        self.last_run_status: str = "Not started"

    def start(self, target_url: str, interval_minutes: int, max_pages: int = 25, max_depth: int = 2) -> None:
        self.stop()
        self.target_url = target_url
        self.interval_minutes = max(1, int(interval_minutes))
        self.max_pages = max_pages
        self.max_depth = max_depth
        self._stop_event.clear()
        self.active = True
        self.next_run = (datetime.now() + timedelta(minutes=self.interval_minutes)).strftime("%Y-%m-%d %H:%M:%S")
        self.last_run_status = "Scheduled and waiting"

        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self.active = False
        self.next_run = None
        self.last_run_status = "Stopped"

    def _worker(self) -> None:
        while not self._stop_event.wait(timeout=self.interval_minutes * 60):
            try:
                self.last_run_status = f"Running scheduled audit at {datetime.now().strftime('%H:%M:%S')}..."
                summary, _, _ = execute_full_audit_pipeline(
                    target_url=self.target_url,
                    max_pages=self.max_pages,
                    max_depth=self.max_depth,
                )
                self.last_run_status = f"Completed at {summary.timestamp} (Score: {summary.overall_score}/100)"
            except Exception as exc:
                self.last_run_status = f"Failed at {datetime.now().strftime('%H:%M:%S')}: {exc}"
            self.next_run = (datetime.now() + timedelta(minutes=self.interval_minutes)).strftime("%Y-%m-%d %H:%M:%S")

    def get_status(self) -> Dict:
        return {
            "active": self.active,
            "target_url": self.target_url,
            "interval_minutes": self.interval_minutes,
            "next_run": self.next_run,
            "last_run_status": self.last_run_status,
        }