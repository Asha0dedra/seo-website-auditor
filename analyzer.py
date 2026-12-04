"""
analyzer.py
Comprehensive On-Page, Technical, Metadata, Headings, Images, Orphan & Link SEO Analyzer.
"""

from collections import defaultdict
from typing import Dict, List

import config
from models import PageData, SEOIssue


class SEOAnalyzer:
    def __init__(
        self,
        pages: Dict[str, PageData],
        external_statuses: Dict[str, int],
        robots_txt_exists: bool,
        sitemap_xml_exists: bool,
        root_url: str,
        robots_txt_content: str = "",
        sitemap_urls_count: int = 0,
    ):
        self.pages = pages
        self.external_statuses = external_statuses
        self.robots_txt_exists = robots_txt_exists
        self.robots_txt_content = robots_txt_content
        self.sitemap_xml_exists = sitemap_xml_exists
        self.sitemap_urls_count = sitemap_urls_count
        self.root_url = root_url
        self.issues: List[SEOIssue] = []

    def analyze(self) -> List[SEOIssue]:
        """Runs all 5-category SEO checks and cross-page structural audits."""
        self.issues.clear()
        self._check_sitewide_technical()

        title_map = defaultdict(list)
        desc_map = defaultdict(list)

        for url, page in self.pages.items():
            self._check_page_technical(page)
            if page.status_code == 200 and not page.error_message:
                self._check_page_metadata(page)
                self._check_page_headings(page)
                self._check_page_images(page)
                self._check_page_on_page_and_links(page)
                if page.title:
                    title_map[page.title.lower()].append(url)
                if page.meta_description:
                    desc_map[page.meta_description.lower()].append(url)

        self._check_duplicates(title_map, "Title Tag")
        self._check_duplicates(desc_map, "Meta Description")
        self._check_broken_links()

        return self.issues

    def _add_issue(
        self,
        title: str,
        affected_url: str,
        category: str,
        severity: str,
        description: str,
        recommendation: str,
    ) -> None:
        self.issues.append(
            SEOIssue(
                title=title,
                affected_url=affected_url,
                category=category,
                severity=severity,
                description=description,
                recommendation=recommendation,
            )
        )

    def _check_sitewide_technical(self) -> None:
        if not self.robots_txt_exists:
            self._add_issue(
                title="Missing robots.txt File",
                affected_url=f"{self.root_url}/robots.txt",
                category="Technical SEO",
                severity="Medium",
                description="No valid robots.txt file was found at the root domain.",
                recommendation="Create a /robots.txt file to manage crawl budget and declare your XML sitemap URL.",
            )
        elif "disallow: /" in self.robots_txt_content.lower().replace(" ", ""):
            self._add_issue(
                title="Restrictive Disallow Rule in robots.txt",
                affected_url=f"{self.root_url}/robots.txt",
                category="Technical SEO",
                severity="High",
                description="robots.txt contains 'Disallow: /' which may block search engines from indexing site sections.",
                recommendation="Review Disallow directives in robots.txt to confirm important pages are crawlable.",
            )

        if not self.sitemap_xml_exists:
            self._add_issue(
                title="Missing XML Sitemap",
                affected_url=f"{self.root_url}/sitemap.xml",
                category="Technical SEO",
                severity="High",
                description="No accessible sitemap.xml file was detected.",
                recommendation="Generate an XML sitemap containing canonical 200-status URLs and submit it to Google Search Console.",
            )
        elif self.sitemap_urls_count == 0:
            self._add_issue(
                title="Empty XML Sitemap",
                affected_url=f"{self.root_url}/sitemap.xml",
                category="Technical SEO",
                severity="Medium",
                description="sitemap.xml exists but contains zero <loc> URL entries.",
                recommendation="Populate sitemap.xml with valid indexable URLs.",
            )

    def _check_page_technical(self, page: PageData) -> None:
        if page.status_code == 0 or page.status_code >= 500:
            self._add_issue(
                title=f"Server / Connection Error ({page.status_code})",
                affected_url=page.url,
                category="Technical SEO",
                severity="Critical",
                description=f"Page failed to load. Error: {page.error_message or 'HTTP 5xx'}",
                recommendation="Check origin server health, SSL handshake, or firewall rate-limiting rules.",
            )
        elif 400 <= page.status_code < 500:
            self._add_issue(
                title=f"Client Error (HTTP {page.status_code})",
                affected_url=page.url,
                category="Technical SEO",
                severity="Critical",
                description=f"Crawled URL returned HTTP {page.status_code}.",
                recommendation="Restore the resource, set a 301 redirect to a relevant page, or remove broken internal links.",
            )

        # Redirect Chain Detection
        if page.redirect_chain:
            hops = len(page.redirect_chain)
            if hops > config.MAX_ACCEPTABLE_REDIRECT_HOPS:
                self._add_issue(
                    title=f"Redirect Chain Detected ({hops} hops)",
                    affected_url=page.url,
                    category="Technical SEO",
                    severity="High",
                    description=f"URL passes through {hops} redirects ({' -> '.join(page.redirect_chain)} -> {page.final_url}).",
                    recommendation="Collapse redirect chains into a single direct 301 redirect and update internal links.",
                )
            else:
                self._add_issue(
                    title="URL Redirect (1 hop)",
                    affected_url=page.url,
                    category="Technical SEO",
                    severity="Low",
                    description=f"URL redirects to {page.final_url}.",
                    recommendation="Update internal anchor tags to link directly to the final canonical URL.",
                )

        # HTTPS Verification
        if not page.is_https:
            self._add_issue(
                title="Page Not Served Over HTTPS",
                affected_url=page.url,
                category="Technical SEO",
                severity="Critical",
                description="Page uses unencrypted HTTP, triggering browser security warnings and ranking demotions.",
                recommendation="Install an SSL/TLS certificate and enforce 301 redirects from HTTP to HTTPS.",
            )

        if page.status_code == 200 and not page.viewport:
            self._add_issue(
                title="Missing Viewport Meta Tag",
                affected_url=page.url,
                category="Technical SEO",
                severity="High",
                description="Missing <meta name='viewport'>, impairing mobile-first indexing and mobile rendering.",
                recommendation="Add <meta name='viewport' content='width=device-width, initial-scale=1'> in <head>.",
            )

        if "noindex" in page.meta_robots.lower():
            self._add_issue(
                title="Page Blocked by Noindex Directive",
                affected_url=page.url,
                category="Technical SEO",
                severity="High",
                description=f"Meta robots directive '{page.meta_robots}' blocks search engine indexing.",
                recommendation="Remove 'noindex' if this page should appear in organic search results.",
            )

        if page.status_code == 200:
            if not page.canonical_url:
                self._add_issue(
                    title="Missing Canonical Tag",
                    affected_url=page.url,
                    category="Technical SEO",
                    severity="Medium",
                    description="No rel='canonical' tag specified.",
                    recommendation=f"Add <link rel='canonical' href='{page.final_url}' /> to prevent duplicate URL indexing.",
                )
            elif page.canonical_url.rstrip("/") != page.final_url.rstrip("/"):
                self._add_issue(
                    title="Non-Self-Referencing Canonical URL",
                    affected_url=page.url,
                    category="Technical SEO",
                    severity="Low",
                    description=f"Canonical points to '{page.canonical_url}' instead of '{page.final_url}'.",
                    recommendation="Confirm whether canonical consolidation to another URL is intentional.",
                )

    def _check_page_metadata(self, page: PageData) -> None:
        if not page.title:
            self._add_issue(
                title="Missing Title Tag",
                affected_url=page.url,
                category="Metadata",
                severity="Critical",
                description="Page has no <title> tag.",
                recommendation="Add a unique, keyword-relevant <title> tag (30–60 characters).",
            )
        else:
            t_len = len(page.title)
            if t_len < config.TITLE_MIN_LENGTH:
                self._add_issue(
                    title="Title Tag Too Short",
                    affected_url=page.url,
                    category="Metadata",
                    severity="Low",
                    description=f"Title length is {t_len} chars ('{page.title}'), below {config.TITLE_MIN_LENGTH} chars.",
                    recommendation="Expand the title with descriptive topic keywords (30–60 characters).",
                )
            elif t_len > config.TITLE_MAX_LENGTH:
                self._add_issue(
                    title="Title Tag Too Long",
                    affected_url=page.url,
                    category="Metadata",
                    severity="Low",
                    description=f"Title length is {t_len} chars and risks SERP truncation.",
                    recommendation="Shorten title tag to 60 characters or fewer.",
                )

        if not page.meta_description:
            self._add_issue(
                title="Missing Meta Description",
                affected_url=page.url,
                category="Metadata",
                severity="Medium",
                description="Page lacks a meta description tag.",
                recommendation="Write a compelling meta description between 70 and 160 characters.",
            )
        else:
            d_len = len(page.meta_description)
            if d_len < config.META_DESC_MIN_LENGTH:
                self._add_issue(
                    title="Meta Description Too Short",
                    affected_url=page.url,
                    category="Metadata",
                    severity="Low",
                    description=f"Meta description is {d_len} characters (minimum recommended: {config.META_DESC_MIN_LENGTH}).",
                    recommendation="Expand meta description to 70–160 characters to improve click-through rate.",
                )
            elif d_len > config.META_DESC_MAX_LENGTH:
                self._add_issue(
                    title="Meta Description Too Long",
                    affected_url=page.url,
                    category="Metadata",
                    severity="Low",
                    description=f"Meta description is {d_len} characters and may truncate in SERPs.",
                    recommendation="Trim meta description to 160 characters or fewer.",
                )

    def _check_page_headings(self, page: PageData) -> None:
        if len(page.h1_tags) == 0:
            self._add_issue(
                title="Missing H1 Heading",
                affected_url=page.url,
                category="Headings",
                severity="High",
                description="No <h1> heading found on the page.",
                recommendation="Add one descriptive <h1> tag summarizing the primary page topic.",
            )
        elif len(page.h1_tags) > 1:
            self._add_issue(
                title=f"Multiple H1 Tags ({len(page.h1_tags)} found)",
                affected_url=page.url,
                category="Headings",
                severity="Medium",
                description="Page contains multiple <h1> tags, weakening top-level topic hierarchy.",
                recommendation="Keep a single <h1> and demote secondary headings to <h2> or <h3>.",
            )

        if not page.h2_tags and page.word_count > 300:
            self._add_issue(
                title="Missing H2 Subheadings",
                affected_url=page.url,
                category="Headings",
                severity="Low",
                description="Long content page has no <h2> subheadings.",
                recommendation="Structure sections using descriptive <h2> and <h3> subheadings.",
            )

    def _check_page_images(self, page: PageData) -> None:
        if page.missing_alt_images:
            cnt = len(page.missing_alt_images)
            self._add_issue(
                title=f"Images Missing ALT Attributes ({cnt})",
                affected_url=page.url,
                category="Images",
                severity="Medium",
                description=f"{cnt} of {page.total_images} images lack descriptive alt text.",
                recommendation="Add descriptive alt attributes to all informative images.",
            )

        if page.oversized_images:
            cnt = len(page.oversized_images)
            largest = max(img["size_kb"] for img in page.oversized_images)
            self._add_issue(
                title=f"Large Unoptimized Images ({cnt} > {int(config.MAX_IMAGE_SIZE_KB)} KB)",
                affected_url=page.url,
                category="Images",
                severity="Medium",
                description=f"{cnt} image(s) exceed {int(config.MAX_IMAGE_SIZE_KB)} KB (largest: {largest} KB), slowing page load.",
                recommendation="Compress images and serve modern next-gen formats (WebP/AVIF) with responsive srcset.",
            )

    def _check_page_on_page_and_links(self, page: PageData) -> None:
        # Content Length Analysis
        if page.word_count == 0:
            self._add_issue(
                title="Empty Page Content",
                affected_url=page.url,
                category="On-Page SEO",
                severity="Critical",
                description="Zero body words extracted (page may be empty or purely client-side rendered).",
                recommendation="Ensure indexable HTML text is rendered on initial server response.",
            )
        elif page.word_count < config.MIN_WORD_COUNT:
            self._add_issue(
                title=f"Thin / Short Content ({page.word_count} words)",
                affected_url=page.url,
                category="On-Page SEO",
                severity="Medium",
                description=f"Word count ({page.word_count}) is below the {config.MIN_WORD_COUNT}-word benchmark.",
                recommendation="Expand content depth with helpful, original information matching user intent.",
            )

        # Orphan Page Detection (non-root page with 0 inbound internal links)
        if page.depth > 0 and page.inbound_internal_count == 0 and len(self.pages) > 1:
            self._add_issue(
                title="Orphan Page Detected (0 Inbound Internal Links)",
                affected_url=page.url,
                category="On-Page SEO",
                severity="High",
                description="Page has no incoming internal links from other crawled pages, making it hard for crawlers and users to discover.",
                recommendation="Add contextual internal links pointing to this URL from relevant category or hub pages.",
            )

        # Weak Outbound Internal Linking
        if len(page.internal_links) == 0 and len(self.pages) > 1:
            self._add_issue(
                title="Dead-End Page (No Outbound Internal Links)",
                affected_url=page.url,
                category="On-Page SEO",
                severity="Low",
                description="Page contains zero outbound internal links to other site pages.",
                recommendation="Add internal links to related articles, services, or navigation hubs to distribute link equity.",
            )

    def _check_duplicates(self, value_map: Dict[str, List[str]], label: str) -> None:
        for _, urls in value_map.items():
            if len(urls) > 1:
                for url in urls:
                    self._add_issue(
                        title=f"Duplicate {label}",
                        affected_url=url,
                        category="Metadata",
                        severity="High" if label == "Title Tag" else "Medium",
                        description=f"Identical {label.lower()} detected across {len(urls)} pages.",
                        recommendation=f"Write a unique {label.lower()} specifically tailored to each URL.",
                    )

    def _check_broken_links(self) -> None:
        for page_url, page in self.pages.items():
            for link in page.internal_links:
                target = self.pages.get(link)
                if target and (target.status_code == 0 or target.status_code >= 400):
                    self._add_issue(
                        title=f"Broken Internal Link (HTTP {target.status_code})",
                        affected_url=page_url,
                        category="Technical SEO",
                        severity="High",
                        description=f"Links to broken internal URL: {link}",
                        recommendation="Update the link to an active 200-status URL or remove the dead anchor.",
                    )

            for ext_link in page.external_links:
                status = self.external_statuses.get(ext_link)
                if status is not None and (status == 0 or status >= 400):
                    self._add_issue(
                        title=f"Broken External Link (HTTP {status})",
                        affected_url=page_url,
                        category="Technical SEO",
                        severity="Medium",
                        description=f"Outbound link '{ext_link}' returned HTTP {status}.",
                        recommendation="Replace the broken outbound link with a working reference or remove it.",
                    )