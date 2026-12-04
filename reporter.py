"""
reporter.py
Automated report generation for CSV, JSON, styled Excel (.xlsx), and PDF (ReportLab).
"""

from html import escape
from io import BytesIO
import json
from typing import Dict, List, Optional, Union

import pandas as pd
from openpyxl.styles import Font, PatternFill, Alignment
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

from models import AuditSummary, PageData, SEOIssue
from scorer import SEOScorer


class SEOReporter:
    SEVERITY_ORDER = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}

    @staticmethod
    def pages_to_dataframe(
        pages: Union[Dict[str, PageData], List[Dict]],
        issues: Optional[Union[List[SEOIssue], List[Dict]]] = None,
    ) -> pd.DataFrame:
        if not pages:
            return pd.DataFrame()

        page_metrics = SEOScorer.calculate_page_scores(pages, issues or [])

        if isinstance(pages, dict):
            records = []
            for p in pages.values():
                pm = page_metrics.get(p.url, {})
                records.append({
                    "URL": p.url,
                    "SEO Score": pm.get("seo_score", 100.0),
                    "Issues": pm.get("issue_count", 0),
                    "Status": p.status_code,
                    "Depth": p.depth,
                    "Load Time (ms)": p.response_time_ms,
                    "HTTPS": "Yes" if p.is_https else "No",
                    "Title": p.title,
                    "Title Len": len(p.title),
                    "Meta Description": p.meta_description,
                    "Meta Desc Len": len(p.meta_description),
                    "H1 Count": len(p.h1_tags),
                    "H2 Count": len(p.h2_tags),
                    "H3 Count": len(p.h3_tags),
                    "Words": p.word_count,
                    "Total Images": p.total_images,
                    "Missing ALT": len(p.missing_alt_images),
                    "Oversized Imgs": len(p.oversized_images),
                    "Internal Links": len(p.internal_links),
                    "Inbound Links": p.inbound_internal_count,
                    "External Links": len(p.external_links),
                    "In Sitemap": "Yes" if p.in_sitemap else "No",
                    "Canonical": p.canonical_url,
                    "Meta Robots": p.meta_robots,
                    "Main Recommendation": pm.get("main_recommendation", ""),
                })
            return pd.DataFrame(records)

        records = []
        for row in pages:
            url = row["url"]
            pm = page_metrics.get(url, {})
            title = row.get("title") or ""
            meta_desc = row.get("meta_description") or ""
            missing_alt = row.get("missing_alt_count", 0)
            records.append({
                "URL": url,
                "SEO Score": pm.get("seo_score", 100.0),
                "Issues": pm.get("issue_count", 0),
                "Status": row["status_code"],
                "Depth": row["depth"],
                "Load Time (ms)": row["response_time_ms"],
                "HTTPS": "Yes" if row["is_https"] else "No",
                "Title": title,
                "Title Len": len(title),
                "Meta Description": meta_desc,
                "Meta Desc Len": len(meta_desc),
                "H1 Count": row["h1_count"],
                "H2 Count": row.get("h2_count", 0),
                "H3 Count": row.get("h3_count", 0),
                "Words": row["word_count"],
                "Total Images": row.get("total_images", missing_alt),
                "Missing ALT": missing_alt,
                "Oversized Imgs": row.get("oversized_images_count", 0),
                "Internal Links": row["internal_links_count"],
                "Inbound Links": row.get("inbound_internal_count", 0),
                "External Links": row["external_links_count"],
                "In Sitemap": "Yes" if row.get("in_sitemap") else "No",
                "Canonical": row.get("canonical_url") or "",
                "Meta Robots": row.get("meta_robots") or "",
                "Main Recommendation": pm.get("main_recommendation", ""),
            })
        return pd.DataFrame(records)

    @classmethod
    def issues_to_dataframe(cls, issues: Union[List[SEOIssue], List[Dict]]) -> pd.DataFrame:
        if not issues:
            return pd.DataFrame(
                columns=["Severity", "Category", "Issue Title", "Affected URL", "Description", "Suggested Solution"]
            )

        records = []
        for item in issues:
            if isinstance(item, SEOIssue):
                records.append({
                    "Severity": item.severity,
                    "Category": item.category,
                    "Issue Title": item.title,
                    "Affected URL": item.affected_url,
                    "Description": item.description,
                    "Suggested Solution": item.recommendation,
                })
            else:
                records.append({
                    "Severity": item["severity"],
                    "Category": item["category"],
                    "Issue Title": item["title"],
                    "Affected URL": item["affected_url"],
                    "Description": item["description"],
                    "Suggested Solution": item["recommendation"],
                })

        df = pd.DataFrame(records)
        df["_sort"] = df["Severity"].map(cls.SEVERITY_ORDER).fillna(99)
        df = df.sort_values(by=["_sort", "Category", "Issue Title"]).drop(columns=["_sort"])
        return df.reset_index(drop=True)

    @staticmethod
    def export_json_report(
        summary: Union[AuditSummary, Dict],
        pages_df: pd.DataFrame,
        issues_df: pd.DataFrame,
    ) -> str:
        summary_dict = summary.to_dict() if isinstance(summary, AuditSummary) else summary
        payload = {
            "audit_summary": summary_dict,
            "issues": issues_df.to_dict(orient="records"),
            "crawled_pages": pages_df.to_dict(orient="records"),
        }
        return json.dumps(payload, indent=2)

    @staticmethod
    def export_excel_report(
        summary: Union[AuditSummary, Dict],
        pages_df: pd.DataFrame,
        issues_df: pd.DataFrame,
    ) -> bytes:
        """Generates a multi-sheet styled Excel (.xlsx) workbook using OpenPyXL."""
        s = summary.to_dict() if isinstance(summary, AuditSummary) else summary
        output = BytesIO()

        overview_rows = [
            {"Metric": "Website URL", "Value": s["target_url"]},
            {"Metric": "Audit Date", "Value": s["timestamp"]},
            {"Metric": "Overall SEO Score", "Value": f"{s['overall_score']} / 100"},
            {"Metric": "Total Pages Scanned", "Value": s["pages_crawled"]},
            {"Metric": "Total Issues Detected", "Value": s["total_issues"]},
            {"Metric": "Critical Issues", "Value": s["critical_count"]},
            {"Metric": "High Issues", "Value": s["high_count"]},
            {"Metric": "Medium Issues", "Value": s["medium_count"]},
            {"Metric": "Low Issues", "Value": s["low_count"]},
            {"Metric": "robots.txt Found", "Value": "Yes" if s["robots_txt_exists"] else "No"},
            {"Metric": "sitemap.xml Found", "Value": "Yes" if s["sitemap_xml_exists"] else "No"},
        ]
        for cat, val in s.get("category_scores", {}).items():
            overview_rows.append({"Metric": f"Category Score — {cat}", "Value": f"{val} / 100"})

        overview_df = pd.DataFrame(overview_rows)
        deductions_df = pd.DataFrame(s.get("deductions", []))

        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            overview_df.to_excel(writer, sheet_name="Executive Summary", index=False)
            issues_df.to_excel(writer, sheet_name="SEO Issues & Fixes", index=False)
            pages_df.to_excel(writer, sheet_name="Crawled Pages", index=False)
            if not deductions_df.empty:
                deductions_df.to_excel(writer, sheet_name="Score Deductions", index=False)

            header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
            header_font = Font(color="FFFFFF", bold=True)

            for sheet in writer.book.worksheets:
                for cell in sheet[1]:
                    cell.fill = header_fill
                    cell.font = header_font
                    cell.alignment = Alignment(horizontal="left", vertical="center")
                for col in sheet.columns:
                    max_len = max((len(str(cell.value or "")) for cell in col), default=12)
                    sheet.column_dimensions[col[0].column_letter].width = min(max_len + 4, 55)

        return output.getvalue()

    @staticmethod
    def export_pdf_report(
        summary: Union[AuditSummary, Dict],
        pages_df: pd.DataFrame,
        issues_df: pd.DataFrame,
    ) -> bytes:
        """Generates a formatted executive PDF audit report using ReportLab."""
        s = summary.to_dict() if isinstance(summary, AuditSummary) else summary
        buffer = BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=letter,
            rightMargin=36,
            leftMargin=36,
            topMargin=36,
            bottomMargin=36,
        )

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "AuditTitle",
            parent=styles["Heading1"],
            fontSize=18,
            textColor=colors.HexColor("#0F172A"),
            spaceAfter=6,
        )
        h2_style = ParagraphStyle(
            "SectionH2",
            parent=styles["Heading2"],
            fontSize=13,
            textColor=colors.HexColor("#1E293B"),
            spaceBefore=14,
            spaceAfter=6,
        )
        body_style = ParagraphStyle(
            "BodySmall",
            parent=styles["Normal"],
            fontSize=9,
            leading=12,
        )
        cell_style = ParagraphStyle(
            "TableCell",
            parent=styles["Normal"],
            fontSize=8,
            leading=10,
        )

        story = []
        story.append(Paragraph("SEO Website Audit & Automation Report", title_style))
        story.append(
            Paragraph(
                f"<b>Target Website:</b> {escape(str(s['target_url']))}<br/>"
                f"<b>Audit Date:</b> {escape(str(s['timestamp']))} &nbsp;&nbsp;|&nbsp;&nbsp; "
                f"<b>Pages Scanned:</b> {s['pages_crawled']} &nbsp;&nbsp;|&nbsp;&nbsp; "
                f"<b>Overall SEO Score:</b> {s['overall_score']} / 100",
                body_style,
            )
        )
        story.append(Spacer(1, 12))

        # 1. Category & Severity Summary Table
        story.append(Paragraph("1. SEO Score & Issue Breakdown", h2_style))
        cat_scores = s.get("category_scores", {})
        summary_data = [
            ["Category", "Score (/100)", "Severity Level", "Issue Count"],
            ["On-Page SEO", str(cat_scores.get("On-Page SEO", "-")), "Critical", str(s["critical_count"])],
            ["Technical SEO", str(cat_scores.get("Technical SEO", "-")), "High", str(s["high_count"])],
            ["Metadata", str(cat_scores.get("Metadata", "-")), "Medium", str(s["medium_count"])],
            ["Headings", str(cat_scores.get("Headings", "-")), "Low", str(s["low_count"])],
            ["Images", str(cat_scores.get("Images", "-")), "Total Issues", str(s["total_issues"])],
        ]
        t_summary = Table(summary_data, colWidths=[150, 95, 145, 110])
        t_summary.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("PADDING", (0, 0), (-1, -1), 6),
            ])
        )
        story.append(t_summary)

        # 2. Score Deductions & Actionable Recommendations
        story.append(Paragraph("2. Priority Issues & Recommendations", h2_style))
        if issues_df.empty:
            story.append(Paragraph("No SEO issues were detected during this audit.", body_style))
        else:
            issue_rows = [["Severity", "Category", "Issue & Affected URL", "Recommended Fix"]]
            for _, row in issues_df.head(40).iterrows():
                sev_txt = escape(str(row["Severity"]))
                cat_txt = escape(str(row["Category"]))
                title_txt = escape(str(row["Issue Title"]))
                url_txt = escape(str(row["Affected URL"])[:65])
                fix_txt = escape(str(row["Suggested Solution"]))

                issue_rows.append([
                    Paragraph(f"<b>{sev_txt}</b>", cell_style),
                    Paragraph(cat_txt, cell_style),
                    Paragraph(f"<b>{title_txt}</b><br/>{url_txt}", cell_style),
                    Paragraph(fix_txt, cell_style),
                ])

            t_issues = Table(issue_rows, colWidths=[55, 80, 185, 210], repeatRows=1)
            t_issues.setStyle(
                TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ])
            )
            story.append(t_issues)

        # 3. Audited Pages Overview
        story.append(Paragraph("3. Crawled Pages Overview (Top 30)", h2_style))
        if not pages_df.empty:
            page_rows = [["Page URL", "Status", "Score", "Words", "Issues"]]
            for _, prow in pages_df.head(30).iterrows():
                page_rows.append([
                    Paragraph(escape(str(prow["URL"])[:68]), cell_style),
                    str(prow["Status"]),
                    f"{prow['SEO Score']:.1f}",
                    str(prow["Words"]),
                    str(prow["Issues"]),
                ])
            t_pages = Table(page_rows, colWidths=[290, 55, 60, 60, 65], repeatRows=1)
            t_pages.setStyle(
                TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ])
            )
            story.append(t_pages)

        doc.build(story)
        return buffer.getvalue()