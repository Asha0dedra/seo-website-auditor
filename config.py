"""
config.py
Central configuration for thresholds, crawler behavior, image limits, and scoring weights.
"""

# Crawler Settings
DEFAULT_USER_AGENT = "SEOAuditorBot/1.0 (+https://example.com/bot)"
REQUEST_TIMEOUT = 10  # seconds
DEFAULT_CRAWL_DELAY = 0.5  # seconds between requests
DEFAULT_MAX_PAGES = 50
DEFAULT_MAX_DEPTH = 3
MAX_EXTERNAL_LINK_CHECKS = 50
MAX_IMAGE_SIZE_CHECKS_PER_PAGE = 15

# On-Page & Technical SEO Thresholds
TITLE_MIN_LENGTH = 30
TITLE_MAX_LENGTH = 60
META_DESC_MIN_LENGTH = 70
META_DESC_MAX_LENGTH = 160
MIN_WORD_COUNT = 250
MAX_IMAGE_SIZE_KB = 300.0  # Flag images larger than 300 KB
MAX_ACCEPTABLE_REDIRECT_HOPS = 1

# Severity Penalties for Scoring Deductions
SEVERITY_PENALTIES = {
    "Critical": 15.0,
    "High": 8.0,
    "Medium": 3.5,
    "Low": 1.5,
}

# 5-Pillar Category Weights (must sum to 1.0)
CATEGORY_WEIGHTS = {
    "On-Page SEO": 0.25,
    "Technical SEO": 0.30,
    "Metadata": 0.20,
    "Headings": 0.15,
    "Images": 0.10,
}

# Database Settings
DB_FILENAME = "seo_audits.db"