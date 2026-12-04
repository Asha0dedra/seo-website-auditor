"""
ai_advisor.py
Lightweight AI SEO Copilot powered by Google GenAI SDK (gemini-2.5-flash).
"""

import os
from typing import Dict, Optional
import pandas as pd
import streamlit as st
from google import genai


def get_gemini_api_key() -> Optional[str]:
    """Reads GEMINI_API_KEY from Streamlit secrets (cloud) or environment variables (local)."""
    try:
        if "GEMINI_API_KEY" in st.secrets:
            return st.secrets["GEMINI_API_KEY"]
    except Exception:
        pass
    return os.environ.get("GEMINI_API_KEY")


def generate_ai_seo_roadmap(summary: Dict, issues_df: pd.DataFrame) -> str:
    """Produces a prioritized, domain-specific SEO action plan from real audit data."""
    api_key = get_gemini_api_key()
    if not api_key:
        return "⚠️ `GEMINI_API_KEY` not configured. Add it in `.streamlit/secrets.toml` or Streamlit Cloud Secrets to enable AI insights."

    top_issues_text = "No issues detected."
    if not issues_df.empty:
        grouped = (
            issues_df.groupby(["Severity", "Category", "Issue Title"])
            .size()
            .reset_index(name="Affected Pages")
            .head(15)
        )
        top_issues_text = grouped.to_string(index=False)

    prompt = f"""
You are a senior technical SEO strategist. Analyze this real website audit and write a concise, high-impact 3-step remediation roadmap.

Website: {summary['target_url']}
Overall SEO Score: {summary['overall_score']}/100
Pages Crawled: {summary['pages_crawled']}
Category Scores: {summary.get('category_scores', {})}

Top Detected Issues:
{top_issues_text}

Format your response with:
1. **Quick Wins (Fix Today)** — highest score boost for minimal effort.
2. **Technical & Structural Fixes** — crawlability, canonicals, or internal linking improvements.
3. **Content & Metadata Strategy** — concrete steps to improve CTR and rankings.
Keep it practical, specific to the numbers above, and under 300 words.
"""
    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
        )
        return response.text or "No response generated."
    except Exception as exc:
        return f"AI generation error: {exc}"


def rewrite_page_metadata(url: str, current_title: str, current_desc: str, word_count: int) -> str:
    """Generates SEO-optimized title (45-60 chars) and meta description (135-155 chars) for a specific URL."""
    api_key = get_gemini_api_key()
    if not api_key:
        return "⚠️ `GEMINI_API_KEY` not configured."

    prompt = f"""
Act as an on-page SEO copywriter. Rewrite the Title Tag and Meta Description for this audited webpage.

Page URL: {url}
Current Title ({len(current_title)} chars): "{current_title or 'MISSING'}"
Current Meta Description ({len(current_desc)} chars): "{current_desc or 'MISSING'}"
Extracted Page Word Count: {word_count}

Rules:
- Provide 2 strong options.
- Title Tag MUST be 45–60 characters.
- Meta Description MUST be 135–155 characters with a clear call-to-action.
- Include exact character counts in parentheses next to each suggestion.
"""
    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
        )
        return response.text or "No suggestions returned."
    except Exception as exc:
        return f"AI rewrite error: {exc}"