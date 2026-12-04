"""
app.py
Complete 8-Page Streamlit Dashboard with Clean URL Entry Landing & Gemini AI Copilot.
"""

import streamlit as st
import pandas as pd
import plotly.express as px

import config
from crawler import SEOCrawler
from database import AuditDatabase
from reporter import SEOReporter
from scheduler import execute_full_audit_pipeline, AuditScheduler
from ai_advisor import generate_ai_seo_roadmap, rewrite_page_metadata

# ---------------------------------------------------------------------------
# Page Setup & Styling
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="SEO Website Auditor & Automation",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2.5rem;
        max-width: 1440px;
    }
    h1, h2, h3 {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
        letter-spacing: -0.02em;
    }
    .kpi-card {
        background: linear-gradient(145deg, #1e293b, #0f172a);
        border: 1px solid #334155;
        border-radius: 12px;
        padding: 1.1rem 1.25rem;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
        margin-bottom: 0.75rem;
    }
    .kpi-label {
        font-size: 0.78rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: #94a3b8;
        margin-bottom: 0.35rem;
    }
    .kpi-value {
        font-size: 1.8rem;
        font-weight: 700;
        color: #f8fafc;
        line-height: 1.15;
    }
    .kpi-sub {
        font-size: 0.78rem;
        color: #64748b;
        margin-top: 0.3rem;
    }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

SEVERITY_COLORS = {
    "Critical": "#EF4444",
    "High": "#F97316",
    "Medium": "#EAB308",
    "Low": "#3B82F6",
}


@st.cache_resource
def get_database() -> AuditDatabase:
    return AuditDatabase()


@st.cache_resource
def get_scheduler() -> AuditScheduler:
    return AuditScheduler()


db = get_database()
scheduler = get_scheduler()

# Session State Defaults (Starts clean with no pre-loaded audit)
if "active_summary" not in st.session_state:
    st.session_state.active_summary = None
if "active_pages_df" not in st.session_state:
    st.session_state.active_pages_df = pd.DataFrame()
if "active_issues_df" not in st.session_state:
    st.session_state.active_issues_df = pd.DataFrame()
if "settings" not in st.session_state:
    st.session_state.settings = {
        "max_pages": config.DEFAULT_MAX_PAGES,
        "max_depth": config.DEFAULT_MAX_DEPTH,
        "crawl_delay": config.DEFAULT_CRAWL_DELAY,
    }


def load_audit_into_session(summary_dict: dict, pages_df: pd.DataFrame, issues_df: pd.DataFrame) -> None:
    st.session_state.active_summary = summary_dict
    st.session_state.active_pages_df = pages_df
    st.session_state.active_issues_df = issues_df
    st.session_state.pop("ai_roadmap", None)
    st.session_state.pop("ai_meta_rewrite", None)


def render_kpi_card(label: str, value: str, subtext: str = "", accent_color: str = "#f8fafc") -> None:
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value" style="color: {accent_color};">{value}</div>
            <div class="kpi-sub">{subtext}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def score_color(score: float) -> str:
    if score >= 80:
        return "#22c55e"
    if score >= 55:
        return "#f59e0b"
    return "#ef4444"


def run_interactive_audit(target_url: str, max_pages: int, max_depth: int, crawl_delay: float) -> None:
    is_valid, formatted_url_or_err = SEOCrawler.validate_and_format_url(target_url)
    if not is_valid:
        st.error(f"Invalid URL: {formatted_url_or_err}")
        return

    status_box = st.status("Running Live SEO Website Audit...", expanded=True)
    progress_bar = st.progress(0, text="Initializing crawler...")
    live_counter = st.empty()

    def on_progress(current_idx: int, limit: int, current_url: str) -> None:
        pct = min(0.85, (current_idx / max(1, limit)) * 0.85)
        progress_bar.progress(pct, text=f"Crawling ({current_idx}/{limit}): {current_url}")
        live_counter.caption(f"Total pages scanned: **{current_idx}**")

    try:
        status_box.write("1. Parsing `robots.txt` & `sitemap.xml` and crawling internal pages...")
        summary_obj, crawled_pages, detected_issues = execute_full_audit_pipeline(
            target_url=formatted_url_or_err,
            max_pages=max_pages,
            max_depth=max_depth,
            crawl_delay=crawl_delay,
            db=db,
            progress_callback=on_progress,
        )
        progress_bar.progress(0.95, text="Formatting reports & saving to SQLite...")
        pages_df = SEOReporter.pages_to_dataframe(crawled_pages, detected_issues)
        issues_df = SEOReporter.issues_to_dataframe(detected_issues)
        load_audit_into_session(summary_obj.to_dict(), pages_df, issues_df)

        progress_bar.progress(1.0, text="Audit complete!")
        status_box.update(
            label=f"Audit Complete — {len(crawled_pages)} pages scanned | Score: {summary_obj.overall_score}/100",
            state="complete",
            expanded=False,
        )
        live_counter.empty()
    except Exception as exc:
        progress_bar.empty()
        status_box.update(label="Audit Failed", state="error")
        st.error(f"Audit Error: {exc}")


# ---------------------------------------------------------------------------
# Sidebar Navigation (8 Pages)
# ---------------------------------------------------------------------------
with st.sidebar:
    st.title("🔍 SEO Auditor Pro")
    st.caption("Automated SEO Auditing & AI Intelligence")
    st.divider()

    page_selection = st.radio(
        "Platform Navigation",
        options=[
            "Home Dashboard",
            "Website Audit",
            "SEO Issues",
            "Technical SEO",
            "SEO Reports",
            "Audit History",
            "Audit Comparison",
            "Settings",
        ],
        index=0,
    )

    st.divider()
    if st.session_state.active_summary:
        active_s = st.session_state.active_summary
        st.caption(f"**Active Domain:** `{active_s['domain']}`")
        st.caption(f"**Score:** `{active_s['overall_score']}/100` ({active_s['pages_crawled']} pages)")
        if st.button("🔄 Rerun Current Audit", use_container_width=True):
            run_interactive_audit(
                active_s["target_url"],
                st.session_state.settings["max_pages"],
                st.session_state.settings["max_depth"],
                st.session_state.settings["crawl_delay"],
            )
        if st.button("🧹 Clear Current View", use_container_width=True):
            st.session_state.active_summary = None
            st.session_state.active_pages_df = pd.DataFrame()
            st.session_state.active_issues_df = pd.DataFrame()
            st.rerun()


summary = st.session_state.active_summary
pages_df = st.session_state.active_pages_df
issues_df = st.session_state.active_issues_df


def require_active_audit() -> bool:
    if summary is None or pages_df.empty:
        st.info("No active audit loaded. Enter a website URL on **Home Dashboard** or **Website Audit**, or load a past scan from **Audit History**.")
        return False
    return True


# ===========================================================================
# PAGE 1: HOME DASHBOARD (Starts Clean with URL Input Bar)
# ===========================================================================
if page_selection == "Home Dashboard":
    st.title("SEO Website Auditor & Automation")
    st.caption("Enter any website URL below to run a live technical, on-page, and AI-powered SEO audit.")

    with st.form("home_quick_audit_form"):
        u_col, p_col, d_col, b_col = st.columns([4, 1, 1, 1.5])
        with u_col:
            quick_url = st.text_input(
                "Website URL",
                placeholder="https://example.com",
                label_visibility="collapsed",
            )
        with p_col:
            quick_pages = st.number_input(
                "Max Pages",
                min_value=1,
                max_value=200,
                value=st.session_state.settings["max_pages"],
                label_visibility="collapsed",
                help="Maximum pages to crawl",
            )
        with d_col:
            quick_depth = st.selectbox(
                "Depth",
                options=[0, 1, 2, 3, 4],
                index=st.session_state.settings["max_depth"],
                label_visibility="collapsed",
                help="Crawl depth",
            )
        with b_col:
            quick_submit = st.form_submit_button("🔍 Audit Website", type="primary", use_container_width=True)

    if quick_submit:
        run_interactive_audit(
            quick_url,
            int(quick_pages),
            int(quick_depth),
            float(st.session_state.settings["crawl_delay"]),
        )
        summary = st.session_state.active_summary
        pages_df = st.session_state.active_pages_df
        issues_df = st.session_state.active_issues_df

    if summary is None or pages_df.empty:
        st.info("👆 Enter a website URL above and click **Audit Website** to run a fresh scan, or load a previous scan from **Audit History**.")
    else:
        st.markdown(
            f"**Target:** `{summary['target_url']}` &nbsp;|&nbsp; "
            f"**Scanned:** `{summary['timestamp']}` &nbsp;|&nbsp; "
            f"**robots.txt:** {'✅ Found' if summary['robots_txt_exists'] else '❌ Missing'} &nbsp;|&nbsp; "
            f"**sitemap.xml:** {'✅ Found' if summary['sitemap_xml_exists'] else '❌ Missing'}"
        )
        st.divider()

        healthy_pages = int((pages_df["SEO Score"] >= 80).sum())
        improvement_pages = int((pages_df["SEO Score"] < 80).sum())

        c1, c2, c3, c4 = st.columns(4)
        with c1:
            render_kpi_card(
                "Overall SEO Score",
                f"{summary['overall_score']} / 100",
                "Weighted 5-Pillar Health Index",
                accent_color=score_color(summary["overall_score"]),
            )
        with c2:
            render_kpi_card(
                "Pages Scanned",
                str(summary["pages_crawled"]),
                f"Healthy: {healthy_pages} | Needs Fix: {improvement_pages}",
            )
        with c3:
            render_kpi_card(
                "Total Issues",
                str(summary["total_issues"]),
                f"Critical: {summary['critical_count']} | High: {summary['high_count']}",
            )
        with c4:
            render_kpi_card(
                "Medium & Low Issues",
                f"{summary['medium_count']} / {summary['low_count']}",
                "Medium vs Low priority items",
            )

        # AI SEO Copilot Section
        st.divider()
        st.subheader("🤖 AI SEO Copilot (Gemini)")
        ai_col1, ai_col2 = st.columns(2)

        with ai_col1:
            st.markdown("#### Automated Remediation Roadmap")
            if st.button("✨ Generate AI Action Plan", type="primary", use_container_width=True):
                with st.spinner("Analyzing audit findings with Gemini..."):
                    st.session_state["ai_roadmap"] = generate_ai_seo_roadmap(summary, issues_df)
            if "ai_roadmap" in st.session_state:
                st.markdown(st.session_state["ai_roadmap"])

        with ai_col2:
            st.markdown("#### AI Title & Meta Description Rewriter")
            selected_page_url = st.selectbox(
                "Choose a crawled page to optimize:",
                options=pages_df["URL"].tolist(),
                key="ai_meta_page_select",
            )
            if st.button("✍️ Rewrite Metadata for Selected Page", use_container_width=True):
                row = pages_df[pages_df["URL"] == selected_page_url].iloc[0]
                with st.spinner("Generating SERP-optimized tags..."):
                    st.session_state["ai_meta_rewrite"] = rewrite_page_metadata(
                        url=row["URL"],
                        current_title=str(row.get("Title", "")),
                        current_desc=str(row.get("Meta Description", "")),
                        word_count=int(row.get("Words", 0)),
                    )
            if "ai_meta_rewrite" in st.session_state:
                st.markdown(st.session_state["ai_meta_rewrite"])

        st.divider()
        # 5-Category SEO Score Cards
        st.subheader("5-Pillar Category Scores")
        cat_scores = summary.get("category_scores", {})
        if cat_scores:
            cols = st.columns(len(cat_scores))
            for idx, (cat_name, cat_score) in enumerate(cat_scores.items()):
                with cols[idx]:
                    st.metric(cat_name, f"{cat_score}/100")
                    st.progress(min(1.0, max(0.0, float(cat_score) / 100.0)))

        # Score Deduction Explanations
        st.subheader("Why Points Were Deducted & Top Recommendations")
        deductions = summary.get("deductions", [])
        if deductions:
            ded_df = pd.DataFrame(deductions)[
                ["category", "issue_title", "severity", "occurrences", "points_deducted", "reason", "recommendation"]
            ].rename(
                columns={
                    "category": "Category",
                    "issue_title": "Issue",
                    "severity": "Severity",
                    "occurrences": "Pages Affected",
                    "points_deducted": "Overall Pts Lost",
                    "reason": "Deduction Explanation",
                    "recommendation": "Actionable Fix",
                }
            )
            st.dataframe(ded_df, use_container_width=True, hide_index=True)
        else:
            st.success("Full 100/100 score! Zero points deducted.")

        st.divider()
        st.subheader("Visual Performance Analytics")
        v1, v2 = st.columns(2)
        with v1:
            if not issues_df.empty:
                cat_sev = issues_df.groupby(["Category", "Severity"]).size().reset_index(name="Count")
                fig1 = px.bar(
                    cat_sev,
                    x="Category",
                    y="Count",
                    color="Severity",
                    barmode="stack",
                    title="Issues by Category & Severity",
                    color_discrete_map=SEVERITY_COLORS,
                    template="plotly_dark",
                )
                st.plotly_chart(fig1, use_container_width=True)
        with v2:
            if not issues_df.empty:
                sev_df = issues_df["Severity"].value_counts().reset_index()
                sev_df.columns = ["Severity", "Count"]
                fig2 = px.pie(
                    sev_df,
                    names="Severity",
                    values="Count",
                    hole=0.45,
                    title="Severity Share",
                    color="Severity",
                    color_discrete_map=SEVERITY_COLORS,
                    template="plotly_dark",
                )
                st.plotly_chart(fig2, use_container_width=True)

        v3, v4 = st.columns(2)
        with v3:
            sorted_p = pages_df.sort_values("SEO Score", ascending=True).head(20).copy()
            sorted_p["Short URL"] = sorted_p["URL"].apply(lambda u: u if len(u) <= 42 else "..." + u[-39:])
            fig3 = px.bar(
                sorted_p,
                x="SEO Score",
                y="Short URL",
                orientation="h",
                title="Page-Wise SEO Scores",
                color="SEO Score",
                color_continuous_scale=["#EF4444", "#EAB308", "#22C55E"],
                range_color=[0, 100],
                template="plotly_dark",
            )
            fig3.update_layout(coloraxis_showscale=False)
            st.plotly_chart(fig3, use_container_width=True)
        with v4:
            status_df = pages_df["Status"].astype(str).value_counts().reset_index()
            status_df.columns = ["HTTP Status", "Pages"]
            fig4 = px.bar(
                status_df,
                x="HTTP Status",
                y="Pages",
                color="HTTP Status",
                title="HTTP Status Distribution",
                template="plotly_dark",
            )
            fig4.update_layout(showlegend=False)
            st.plotly_chart(fig4, use_container_width=True)


# ===========================================================================
# PAGE 2: WEBSITE AUDIT
# ===========================================================================
elif page_selection == "Website Audit":
    st.title("Website Audit Launcher")
    st.caption("Configure crawl parameters, execute live website audits, and inspect page-level scores.")

    with st.form("main_audit_form"):
        url_in = st.text_input("Target Website URL", placeholder="https://example.com")
        col1, col2, col3 = st.columns(3)
        with col1:
            pages_in = st.number_input(
                "Maximum Pages",
                min_value=1,
                max_value=500,
                value=st.session_state.settings["max_pages"],
                step=5,
            )
        with col2:
            depth_in = st.selectbox(
                "Crawl Depth",
                options=[0, 1, 2, 3, 4, 5],
                index=st.session_state.settings["max_depth"],
            )
        with col3:
            delay_in = st.slider(
                "Request Delay (seconds)",
                min_value=0.0,
                max_value=3.0,
                value=float(st.session_state.settings["crawl_delay"]),
                step=0.1,
            )
        submitted = st.form_submit_button("Start Live Audit", type="primary", use_container_width=True)

    if submitted:
        run_interactive_audit(url_in, int(pages_in), int(depth_in), float(delay_in))
        summary = st.session_state.active_summary
        pages_df = st.session_state.active_pages_df
        issues_df = st.session_state.active_issues_df

    if summary is not None and not pages_df.empty:
        st.divider()
        st.subheader(f"Audited Pages ({len(pages_df)} scanned)")
        st.dataframe(
            pages_df[
                ["URL", "SEO Score", "Issues", "Status", "Load Time (ms)", "Words", "Inbound Links", "Main Recommendation"]
            ],
            use_container_width=True,
            hide_index=True,
            column_config={
                "URL": st.column_config.LinkColumn("Page URL"),
                "SEO Score": st.column_config.ProgressColumn("SEO Score", min_value=0, max_value=100, format="%.1f"),
            },
        )


# ===========================================================================
# PAGE 3: SEO ISSUES
# ===========================================================================
elif page_selection == "SEO Issues":
    st.title("SEO Issues & Actionable Recommendations")
    if require_active_audit():
        if issues_df.empty:
            st.success("Zero SEO issues detected for this website!")
        else:
            f1, f2, f3, f4 = st.columns(4)
            with f1:
                sev_filter = st.multiselect(
                    "Severity",
                    options=["Critical", "High", "Medium", "Low"],
                    default=["Critical", "High", "Medium", "Low"],
                )
            with f2:
                cats = sorted(issues_df["Category"].unique().tolist())
                cat_filter = st.multiselect("Category", options=cats, default=cats)
            with f3:
                types = sorted(issues_df["Issue Title"].unique().tolist())
                type_filter = st.multiselect("Issue Type", options=types, default=[])
            with f4:
                url_search = st.text_input("Page URL contains", placeholder="/about")

            filtered = issues_df[
                issues_df["Severity"].isin(sev_filter) & issues_df["Category"].isin(cat_filter)
            ]
            if type_filter:
                filtered = filtered[filtered["Issue Title"].isin(type_filter)]
            if url_search:
                filtered = filtered[filtered["Affected URL"].str.contains(url_search, case=False, na=False)]

            st.caption(f"Showing **{len(filtered)}** of **{len(issues_df)}** detected issues")
            st.dataframe(
                filtered,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Affected URL": st.column_config.LinkColumn("Affected URL"),
                    "Suggested Solution": st.column_config.TextColumn("Actionable Recommendation", width="large"),
                },
            )


# ===========================================================================
# PAGE 4: TECHNICAL SEO
# ===========================================================================
elif page_selection == "Technical SEO":
    st.title("Technical SEO & Infrastructure Diagnostics")
    if require_active_audit():
        t1, t2, t3, t4 = st.columns(4)
        with t1:
            render_kpi_card("robots.txt", "Present" if summary["robots_txt_exists"] else "Missing")
        with t2:
            render_kpi_card(
                "XML Sitemap",
                "Present" if summary["sitemap_xml_exists"] else "Missing",
                f"{summary.get('sitemap_urls_count', 0)} URLs indexed in sitemap",
            )
        with t3:
            https_pct = round((pages_df["HTTPS"] == "Yes").mean() * 100, 1)
            render_kpi_card("HTTPS Coverage", f"{https_pct}%", "Encrypted TLS pages")
        with t4:
            orphans = int(((pages_df["Depth"] > 0) & (pages_df["Inbound Links"] == 0)).sum())
            render_kpi_card("Orphan Pages", str(orphans), "Pages with 0 inbound internal links")

        tabs = st.tabs([
            "Crawlability & Canonicals",
            "Metadata & Headings",
            "Images & File Sizes",
            "Internal Linking & Orphans",
            "robots.txt Inspector",
        ])

        with tabs[0]:
            st.dataframe(
                pages_df[["URL", "Status", "HTTPS", "Load Time (ms)", "In Sitemap", "Canonical", "Meta Robots"]],
                use_container_width=True,
                hide_index=True,
            )
        with tabs[1]:
            st.dataframe(
                pages_df[["URL", "Title", "Title Len", "Meta Desc Len", "H1 Count", "H2 Count", "H3 Count"]],
                use_container_width=True,
                hide_index=True,
            )
        with tabs[2]:
            st.dataframe(
                pages_df[["URL", "Total Images", "Missing ALT", "Oversized Imgs"]].sort_values(
                    by=["Missing ALT", "Oversized Imgs"], ascending=False
                ),
                use_container_width=True,
                hide_index=True,
            )
        with tabs[3]:
            st.dataframe(
                pages_df[["URL", "Depth", "Inbound Links", "Internal Links", "External Links", "In Sitemap"]].sort_values(
                    by="Inbound Links", ascending=True
                ),
                use_container_width=True,
                hide_index=True,
            )
        with tabs[4]:
            if summary.get("robots_txt_content"):
                st.code(summary["robots_txt_content"], language="text")
            else:
                st.warning("No robots.txt content available for this domain.")


# ===========================================================================
# PAGE 5: SEO REPORTS
# ===========================================================================
elif page_selection == "SEO Reports":
    st.title("Automated SEO Report Generator")
    st.caption("Export comprehensive executive reports in PDF, Excel (.xlsx), CSV, and JSON formats.")

    if require_active_audit():
        r1, r2, r3, r4 = st.columns(4)
        with r1:
            pdf_bytes = SEOReporter.export_pdf_report(summary, pages_df, issues_df)
            st.download_button(
                label="📄 Download PDF Report",
                data=pdf_bytes,
                file_name=f"seo_report_{summary['domain']}.pdf",
                mime="application/pdf",
                type="primary",
                use_container_width=True,
            )
        with r2:
            xlsx_bytes = SEOReporter.export_excel_report(summary, pages_df, issues_df)
            st.download_button(
                label="📊 Download Excel (.xlsx)",
                data=xlsx_bytes,
                file_name=f"seo_report_{summary['domain']}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )
        with r3:
            csv_bytes = issues_df.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="📑 Download Issues (CSV)",
                data=csv_bytes,
                file_name=f"seo_issues_{summary['domain']}.csv",
                mime="text/csv",
                use_container_width=True,
            )
        with r4:
            json_bytes = SEOReporter.export_json_report(summary, pages_df, issues_df).encode("utf-8")
            st.download_button(
                label="🧾 Download Full JSON",
                data=json_bytes,
                file_name=f"seo_audit_{summary['domain']}.json",
                mime="application/json",
                use_container_width=True,
            )

        st.divider()
        st.subheader("Report Preview — Executive Summary")
        st.json({
            "website_url": summary["target_url"],
            "audit_date": summary["timestamp"],
            "overall_seo_score": summary["overall_score"],
            "pages_scanned": summary["pages_crawled"],
            "total_issues": summary["total_issues"],
            "severity_breakdown": {
                "Critical": summary["critical_count"],
                "High": summary["high_count"],
                "Medium": summary["medium_count"],
                "Low": summary["low_count"],
            },
            "category_scores": summary["category_scores"],
        })


# ===========================================================================
# PAGE 6: AUDIT HISTORY
# ===========================================================================
elif page_selection == "Audit History":
    st.title("Historical Audit Archive (SQLite)")
    audits = db.get_all_audits()

    if not audits:
        st.info("No historical audits saved yet.")
    else:
        hist_df = pd.DataFrame(audits)[
            ["id", "timestamp", "domain", "target_url", "pages_crawled", "total_issues", "overall_score"]
        ].rename(
            columns={
                "id": "Audit ID",
                "timestamp": "Audit Date",
                "domain": "Domain",
                "target_url": "Target URL",
                "pages_crawled": "Pages",
                "total_issues": "Issues",
                "overall_score": "SEO Score",
            }
        )
        st.dataframe(hist_df, use_container_width=True, hide_index=True)

        if len(hist_df) >= 2:
            st.subheader("SEO Score Trend Over Time")
            trend_df = hist_df.sort_values("Audit ID")
            fig_trend = px.line(
                trend_df,
                x="Audit Date",
                y="SEO Score",
                color="Domain",
                markers=True,
                range_y=[0, 100],
                template="plotly_dark",
            )
            st.plotly_chart(fig_trend, use_container_width=True)

        st.divider()
        c_sel, c_load, c_rerun, c_del = st.columns([3, 1, 1, 1])
        with c_sel:
            chosen_id = st.selectbox(
                "Select Audit Record",
                options=[a["id"] for a in audits],
                format_func=lambda aid: next(
                    f"#{a['id']} — {a['domain']} ({a['timestamp']}) | Score: {a['overall_score']}"
                    for a in audits
                    if a["id"] == aid
                ),
            )
        with c_load:
            st.write("")
            st.write("")
            if st.button("Load Audit", use_container_width=True):
                loaded = db.get_audit_details(chosen_id)
                if loaded:
                    s_d, p_r, i_r = loaded
                    load_audit_into_session(
                        s_d,
                        SEOReporter.pages_to_dataframe(p_r, i_r),
                        SEOReporter.issues_to_dataframe(i_r),
                    )
                    st.success(f"Loaded Audit #{chosen_id} into active workspace.")
        with c_rerun:
            st.write("")
            st.write("")
            if st.button("Rerun Audit", use_container_width=True):
                target_rec = next(a for a in audits if a["id"] == chosen_id)
                run_interactive_audit(
                    target_rec["target_url"],
                    st.session_state.settings["max_pages"],
                    st.session_state.settings["max_depth"],
                    st.session_state.settings["crawl_delay"],
                )
        with c_del:
            st.write("")
            st.write("")
            if st.button("Delete", use_container_width=True):
                db.delete_audit(chosen_id)
                st.rerun()


# ===========================================================================
# PAGE 7: AUDIT COMPARISON
# ===========================================================================
elif page_selection == "Audit Comparison":
    st.title("Compare Previous vs. Current SEO Audits")
    audits = db.get_all_audits()

    if len(audits) < 2:
        st.info("Run at least 2 audits to compare historical SEO improvements and regressions.")
    else:
        col_a, col_b = st.columns(2)
        with col_a:
            baseline_id = st.selectbox(
                "Baseline Audit (Previous)",
                options=[a["id"] for a in audits],
                index=min(1, len(audits) - 1),
                format_func=lambda aid: next(
                    f"#{a['id']} — {a['domain']} ({a['timestamp']}) [Score: {a['overall_score']}]"
                    for a in audits
                    if a["id"] == aid
                ),
            )
        with col_b:
            current_id = st.selectbox(
                "Comparison Audit (Current)",
                options=[a["id"] for a in audits],
                index=0,
                format_func=lambda aid: next(
                    f"#{a['id']} — {a['domain']} ({a['timestamp']}) [Score: {a['overall_score']}]"
                    for a in audits
                    if a["id"] == aid
                ),
            )

        base_audit = next(a for a in audits if a["id"] == baseline_id)
        curr_audit = next(a for a in audits if a["id"] == current_id)

        st.divider()
        m1, m2, m3, m4 = st.columns(4)
        with m1:
            delta_score = round(curr_audit["overall_score"] - base_audit["overall_score"], 1)
            st.metric("Overall SEO Score", f"{curr_audit['overall_score']}/100", delta=f"{delta_score:+.1f}")
        with m2:
            delta_issues = curr_audit["total_issues"] - base_audit["total_issues"]
            st.metric(
                "Total Issues",
                curr_audit["total_issues"],
                delta=f"{delta_issues:+d}",
                delta_color="inverse",
            )
        with m3:
            delta_crit = curr_audit["critical_count"] - base_audit["critical_count"]
            st.metric(
                "Critical Issues",
                curr_audit["critical_count"],
                delta=f"{delta_crit:+d}",
                delta_color="inverse",
            )
        with m4:
            delta_pages = curr_audit["pages_crawled"] - base_audit["pages_crawled"]
            st.metric("Pages Scanned", curr_audit["pages_crawled"], delta=f"{delta_pages:+d}")

        comp_rows = []
        for cat in config.CATEGORY_WEIGHTS.keys():
            b_val = base_audit.get("category_scores", {}).get(cat, 0.0)
            c_val = curr_audit.get("category_scores", {}).get(cat, 0.0)
            comp_rows.append({"Category": cat, "Audit": f"Baseline (#{baseline_id})", "Score": b_val})
            comp_rows.append({"Category": cat, "Audit": f"Current (#{current_id})", "Score": c_val})

        comp_df = pd.DataFrame(comp_rows)
        fig_comp = px.bar(
            comp_df,
            x="Category",
            y="Score",
            color="Audit",
            barmode="group",
            range_y=[0, 100],
            title="Category Score Comparison",
            template="plotly_dark",
        )
        st.plotly_chart(fig_comp, use_container_width=True)


# ===========================================================================
# PAGE 8: SETTINGS & AUTOMATED SCHEDULER
# ===========================================================================
elif page_selection == "Settings":
    st.title("Audit Engine Settings & Automation Scheduler")

    st.subheader("1. Default Crawler & Threshold Preferences")
    with st.form("settings_form"):
        s_pages = st.number_input("Default Max Pages", 1, 500, st.session_state.settings["max_pages"])
        s_depth = st.slider("Default Crawl Depth", 0, 5, st.session_state.settings["max_depth"])
        s_delay = st.slider("Default Request Delay (sec)", 0.0, 5.0, float(st.session_state.settings["crawl_delay"]), 0.1)
        if st.form_submit_button("Save Preferences"):
            st.session_state.settings["max_pages"] = int(s_pages)
            st.session_state.settings["max_depth"] = int(s_depth)
            st.session_state.settings["crawl_delay"] = float(s_delay)
            st.success("Default preferences saved for this session.")

    st.divider()
    st.subheader("2. Automated Recurring Audit Scheduler")
    st.caption("Schedule periodic background audits that automatically save results to SQLite.")

    sched_status = scheduler.get_status()
    if sched_status["active"]:
        st.success(
            f"**Scheduler Active** — Target: `{sched_status['target_url']}` | "
            f"Every `{sched_status['interval_minutes']}` min | Next Run: `{sched_status['next_run']}`"
        )
    else:
        st.info(f"Scheduler Status: **{sched_status['last_run_status']}**")

    sc1, sc2, sc3 = st.columns([3, 1, 1])
    with sc1:
        sched_url = st.text_input(
            "URL to Monitor Automatically",
            value=summary["target_url"] if summary else "",
            placeholder="https://example.com",
        )
    with sc2:
        sched_interval = st.number_input("Interval (minutes)", min_value=1, max_value=10080, value=60)
    with sc3:
        st.write("")
        st.write("")
        if st.button("Start Schedule", type="primary", use_container_width=True):
            valid, clean_u = SEOCrawler.validate_and_format_url(sched_url)
            if not valid:
                st.error(clean_u)
            else:
                scheduler.start(
                    target_url=clean_u,
                    interval_minutes=int(sched_interval),
                    max_pages=st.session_state.settings["max_pages"],
                    max_depth=st.session_state.settings["max_depth"],
                )
                st.rerun()

    if sched_status["active"]:
        if st.button("Stop Scheduled Audits", type="secondary"):
            scheduler.stop()
            st.rerun()