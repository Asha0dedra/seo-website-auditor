"""
models.py
Core data models for crawled pages, SEO issues, score deductions, and audit summaries.
"""

from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional
from datetime import datetime


@dataclass
class PageData:
    url: str
    final_url: str
    status_code: int
    redirect_chain: List[str] = field(default_factory=list)
    depth: int = 0
    response_time_ms: float = 0.0
    is_https: bool = False
    title: str = ""
    meta_description: str = ""
    meta_robots: str = ""
    viewport: str = ""
    canonical_url: str = ""
    h1_tags: List[str] = field(default_factory=list)
    h2_tags: List[str] = field(default_factory=list)
    h3_tags: List[str] = field(default_factory=list)
    word_count: int = 0
    total_images: int = 0
    missing_alt_images: List[str] = field(default_factory=list)
    oversized_images: List[Dict[str, float]] = field(default_factory=list)
    internal_links: List[str] = field(default_factory=list)
    external_links: List[str] = field(default_factory=list)
    inbound_internal_count: int = 0
    in_sitemap: bool = False
    error_message: Optional[str] = None

    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class SEOIssue:
    title: str
    affected_url: str
    category: str       # On-Page SEO, Technical SEO, Metadata, Headings, Images
    severity: str       # Critical, High, Medium, Low
    description: str
    recommendation: str

    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class ScoreDeduction:
    category: str
    issue_title: str
    severity: str
    occurrences: int
    points_deducted: float
    reason: str
    recommendation: str

    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class AuditSummary:
    target_url: str
    domain: str
    timestamp: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    pages_crawled: int = 0
    total_issues: int = 0
    critical_count: int = 0
    high_count: int = 0
    medium_count: int = 0
    low_count: int = 0
    overall_score: float = 0.0
    category_scores: Dict[str, float] = field(default_factory=dict)
    deductions: List[Dict] = field(default_factory=list)
    robots_txt_exists: bool = False
    robots_txt_content: str = ""
    sitemap_xml_exists: bool = False
    sitemap_urls_count: int = 0
    audit_id: Optional[int] = None

    def to_dict(self) -> Dict:
        return asdict(self)