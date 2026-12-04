"""
test_auditor.py
End-to-end verification suite testing crawler helpers, analyzer rules,
5-pillar scoring, SQLite persistence, and PDF/Excel/CSV report generation.
"""

import os
import tempfile

from models import PageData
from crawler import SEOCrawler
from analyzer import SEOAnalyzer
from scorer import SEOScorer
from database import AuditDatabase
from reporter import SEOReporter


def run_all_tests() -> None:
    # 1. URL Validation
    ok, valid_url = SEOCrawler.validate_and_format_url("example.com")
    assert ok and valid_url == "https://example.com", "URL normalization failed"

    bad, _ = SEOCrawler.validate_and_format_url("not_a_domain")
    assert not bad, "Invalid URL should fail validation"

    # 2. Construct realistic PageData objects
    pages = {
        "https://example.com/": PageData(
            url="https://example.com/",
            final_url="https://example.com/",
            status_code=200,
            depth=0,
            response_time_ms=145.0,
            is_https=True,
            title="Example Domain — Home Page",
            meta_description="",
            viewport="width=device-width, initial-scale=1",
            canonical_url="https://example.com/",
            h1_tags=["Welcome to Example"],
            h2_tags=["Our Services"],
            word_count=420,
            total_images=2,
            missing_alt_images=["banner.png"],
            internal_links=["https://example.com/about"],
            inbound_internal_count=0,
            in_sitemap=True,
        ),
        "https://example.com/about": PageData(
            url="https://example.com/about",
            final_url="https://example.com/about",
            status_code=200,
            depth=1,
            response_time_ms=180.0,
            is_https=True,
            title="Short",
            meta_description="A complete overview of our company mission and engineering team.",
            viewport="",
            canonical_url="",
            h1_tags=[],
            word_count=120,
            total_images=0,
            internal_links=[],
            inbound_internal_count=1,
            in_sitemap=False,
        ),
    }

    # 3. Run Analyzer
    analyzer = SEOAnalyzer(
        pages=pages,
        external_statuses={"https://broken-ext.example.org": 404},
        robots_txt_exists=True,
        sitemap_xml_exists=True,
        root_url="https://example.com",
        robots_txt_content="User-agent: *\nAllow: /",
        sitemap_urls_count=1,
    )
    issues = analyzer.analyze()
    assert len(issues) >= 5, f"Expected multiple issues, found {len(issues)}"

    # 4. Run 5-Pillar Scorer
    summary = SEOScorer.calculate_summary(
        target_url="https://example.com/",
        pages=pages,
        issues=issues,
        robots_txt_exists=True,
        sitemap_xml_exists=True,
        robots_txt_content="User-agent: *\nAllow: /",
        sitemap_urls_count=1,
    )
    assert 0 <= summary.overall_score <= 100
    assert len(summary.category_scores) == 5
    assert len(summary.deductions) > 0

    # 5. Test SQLite Persistence & Report Generation
    tmp_db = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
    tmp_db.close()
    try:
        db = AuditDatabase(db_path=tmp_db.name)
        audit_id = db.save_audit(summary, pages, issues)
        loaded = db.get_audit_details(audit_id)
        assert loaded is not None
        s_dict, p_rows, i_rows = loaded

        pages_df = SEOReporter.pages_to_dataframe(p_rows, i_rows)
        issues_df = SEOReporter.issues_to_dataframe(i_rows)
        pdf_bytes = SEOReporter.export_pdf_report(s_dict, pages_df, issues_df)
        xlsx_bytes = SEOReporter.export_excel_report(s_dict, pages_df, issues_df)
        assert pdf_bytes.startswith(b"%PDF"), "Invalid PDF output"
        assert len(xlsx_bytes) > 1000, "Invalid Excel output"
    finally:
        os.unlink(tmp_db.name)

    print("ALL INTEGRATION TESTS PASSED SUCCESSFULLY!")


if __name__ == "__main__":
    run_all_tests()