"""
scorer.py
5-Pillar Weighted SEO Health Scoring Engine with Transparent Deduction Explanations.
"""

from collections import defaultdict
from typing import Dict, List, Union
import urllib.parse

import config
from models import AuditSummary, PageData, SEOIssue, ScoreDeduction


class SEOScorer:
    @staticmethod
    def calculate_summary(
        target_url: str,
        pages: Dict[str, PageData],
        issues: List[SEOIssue],
        robots_txt_exists: bool,
        sitemap_xml_exists: bool,
        robots_txt_content: str = "",
        sitemap_urls_count: int = 0,
    ) -> AuditSummary:
        domain = urllib.parse.urlparse(target_url).netloc.lower()
        num_pages = max(1, len(pages))

        severity_counts = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0}
        category_penalties: Dict[str, float] = {cat: 0.0 for cat in config.CATEGORY_WEIGHTS}

        # Group issues by (category, title, severity) to generate clear deduction explanations
        grouped_issues = defaultdict(list)

        for issue in issues:
            if issue.severity in severity_counts:
                severity_counts[issue.severity] += 1

            base_penalty = config.SEVERITY_PENALTIES.get(issue.severity, 1.5)
            cat = issue.category if issue.category in category_penalties else "Technical SEO"
            normalized_penalty = base_penalty / (num_pages ** 0.65)
            category_penalties[cat] += normalized_penalty
            grouped_issues[(cat, issue.title, issue.severity)].append(issue)

        category_scores: Dict[str, float] = {}
        for cat, raw_penalty in category_penalties.items():
            score = max(0.0, min(100.0, 100.0 - raw_penalty))
            category_scores[cat] = round(score, 1)

        overall_score = sum(
            category_scores[cat] * weight
            for cat, weight in config.CATEGORY_WEIGHTS.items()
        )
        overall_score = round(max(0.0, min(100.0, overall_score)), 1)

        # Build detailed deduction log explaining why points were lost
        deductions: List[Dict] = []
        for (cat, title, sev), iss_list in grouped_issues.items():
            base_pen = config.SEVERITY_PENALTIES.get(sev, 1.5)
            cat_points = round((base_pen * len(iss_list)) / (num_pages ** 0.65), 2)
            overall_impact = round(cat_points * config.CATEGORY_WEIGHTS.get(cat, 0.2), 2)
            deductions.append(
                ScoreDeduction(
                    category=cat,
                    issue_title=title,
                    severity=sev,
                    occurrences=len(iss_list),
                    points_deducted=overall_impact,
                    reason=f"{len(iss_list)} page(s) triggered '{title}' ({sev} severity), reducing {cat} by {cat_points} pts (-{overall_impact} overall).",
                    recommendation=iss_list[0].recommendation,
                ).to_dict()
            )

        deductions.sort(key=lambda d: d["points_deducted"], reverse=True)

        return AuditSummary(
            target_url=target_url,
            domain=domain,
            pages_crawled=len(pages),
            total_issues=len(issues),
            critical_count=severity_counts["Critical"],
            high_count=severity_counts["High"],
            medium_count=severity_counts["Medium"],
            low_count=severity_counts["Low"],
            overall_score=overall_score,
            category_scores=category_scores,
            deductions=deductions,
            robots_txt_exists=robots_txt_exists,
            robots_txt_content=robots_txt_content,
            sitemap_xml_exists=sitemap_xml_exists,
            sitemap_urls_count=sitemap_urls_count,
        )

    @staticmethod
    def calculate_page_scores(
        pages: Union[Dict[str, PageData], List[Dict]],
        issues: Union[List[SEOIssue], List[Dict]],
    ) -> Dict[str, Dict]:
        """Computes individual SEO score, issue count, and top recommendation per URL."""
        page_issues_map = defaultdict(list)
        for item in issues:
            url = item.affected_url if isinstance(item, SEOIssue) else item["affected_url"]
            page_issues_map[url].append(item)

        urls = list(pages.keys()) if isinstance(pages, dict) else [p["url"] for p in pages]
        severity_rank = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
        results: Dict[str, Dict] = {}

        for url in urls:
            p_issues = page_issues_map.get(url, [])
            penalty = sum(
                config.SEVERITY_PENALTIES.get(
                    iss.severity if isinstance(iss, SEOIssue) else iss["severity"], 1.5
                )
                for iss in p_issues
            )
            score = round(max(0.0, min(100.0, 100.0 - penalty)), 1)

            if p_issues:
                sorted_iss = sorted(
                    p_issues,
                    key=lambda x: severity_rank.get(
                        x.severity if isinstance(x, SEOIssue) else x["severity"], 99
                    ),
                )
                top = sorted_iss[0]
                main_rec = top.recommendation if isinstance(top, SEOIssue) else top["recommendation"]
            else:
                main_rec = "No issues detected — page meets SEO best practices."

            results[url] = {
                "seo_score": score,
                "issue_count": len(p_issues),
                "main_recommendation": main_rec,
            }

        return results