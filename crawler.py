"""
crawler.py
Website crawler with robots.txt parsing, XML sitemap parsing, URL normalization,
HTML metadata extraction, image file size inspection, and link verification.
"""

import time
import urllib.parse
import urllib.robotparser
import xml.etree.ElementTree as ET
from collections import deque
from typing import Dict, List, Set, Tuple, Callable, Optional

import requests
from bs4 import BeautifulSoup

import config
from models import PageData


class SEOCrawler:
    def __init__(
        self,
        base_url: str,
        max_pages: int = config.DEFAULT_MAX_PAGES,
        max_depth: int = config.DEFAULT_MAX_DEPTH,
        crawl_delay: float = config.DEFAULT_CRAWL_DELAY,
        user_agent: str = config.DEFAULT_USER_AGENT,
    ):
        self.raw_url = base_url.strip()
        self.base_url = self._normalize_base_url(self.raw_url)
        parsed = urllib.parse.urlparse(self.base_url)
        self.scheme = parsed.scheme
        self.domain = parsed.netloc.lower()
        self.root_url = f"{self.scheme}://{self.domain}"

        self.max_pages = max(1, max_pages)
        self.max_depth = max(0, max_depth)
        self.crawl_delay = max(0.0, crawl_delay)
        self.user_agent = user_agent

        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
        })

        self.robot_parser = urllib.robotparser.RobotFileParser()
        self.robots_txt_exists = False
        self.robots_txt_content = ""
        self.sitemap_xml_exists = False
        self.sitemap_urls: Set[str] = set()

        self.crawled_pages: Dict[str, PageData] = {}
        self.external_link_statuses: Dict[str, int] = {}
        self._image_size_cache: Dict[str, Optional[float]] = {}

    @staticmethod
    def validate_and_format_url(url: str) -> Tuple[bool, str]:
        """Validates user input URL and ensures scheme is present."""
        if not url or not isinstance(url, str):
            return False, "URL cannot be empty."
        cleaned = url.strip()
        if not cleaned.startswith(("http://", "https://")):
            cleaned = "https://" + cleaned
        parsed = urllib.parse.urlparse(cleaned)
        if not parsed.netloc or "." not in parsed.netloc:
            return False, "Invalid domain format. Example: https://example.com"
        return True, cleaned

    def _normalize_base_url(self, url: str) -> str:
        is_valid, formatted = self.validate_and_format_url(url)
        if not is_valid:
            raise ValueError(formatted)
        return self._canonicalize_url(formatted)

    def _canonicalize_url(self, url: str) -> str:
        """Strips URL fragments and normalizes trailing slashes."""
        parsed = urllib.parse.urlparse(url)
        clean_path = parsed.path if parsed.path else "/"
        if clean_path != "/" and clean_path.endswith("/"):
            clean_path = clean_path.rstrip("/")
        return urllib.parse.urlunparse((
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            clean_path,
            "",
            parsed.query,
            "",
        ))

    def _is_internal_url(self, url: str) -> bool:
        return urllib.parse.urlparse(url).netloc.lower() == self.domain

    def _is_crawlable_asset(self, url: str) -> bool:
        skip_extensions = (
            ".pdf", ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp",
            ".zip", ".rar", ".tar", ".gz", ".mp4", ".mp3", ".avi",
            ".css", ".js", ".json", ".xml", ".ico", ".woff", ".woff2", ".ttf"
        )
        path = urllib.parse.urlparse(url).path.lower()
        return not path.endswith(skip_extensions)

    def _parse_sitemap_xml(self, sitemap_url: str, depth: int = 0) -> None:
        """Parses standard XML sitemaps and sitemap indexes recursively (up to depth 2)."""
        if depth > 2 or len(self.sitemap_urls) >= 2000:
            return
        try:
            resp = self.session.get(sitemap_url, timeout=config.REQUEST_TIMEOUT)
            if resp.status_code != 200:
                return
            root = ET.fromstring(resp.content)
            self.sitemap_xml_exists = True

            for elem in root.iter():
                tag_name = elem.tag.split("}")[-1].lower()
                if tag_name == "loc" and elem.text:
                    loc = elem.text.strip()
                    if loc.endswith(".xml") and loc != sitemap_url:
                        self._parse_sitemap_xml(loc, depth + 1)
                    else:
                        self.sitemap_urls.add(self._canonicalize_url(loc))
        except (requests.RequestException, ET.ParseError):
            return

    def check_robots_and_sitemap(self) -> None:
        """Fetches and parses robots.txt and XML sitemaps."""
        robots_url = f"{self.root_url}/robots.txt"
        try:
            resp = self.session.get(robots_url, timeout=config.REQUEST_TIMEOUT)
            if resp.status_code == 200 and "html" not in resp.headers.get("Content-Type", "").lower():
                self.robots_txt_exists = True
                self.robots_txt_content = resp.text[:4000]
                self.robot_parser.parse(resp.text.splitlines())
                rb_delay = self.robot_parser.crawl_delay(self.user_agent)
                if rb_delay and float(rb_delay) > self.crawl_delay:
                    self.crawl_delay = float(rb_delay)
            else:
                self.robots_txt_exists = False
                self.robot_parser.allow_all = True
        except requests.RequestException:
            self.robots_txt_exists = False
            self.robot_parser.allow_all = True

        sitemaps_to_check = [f"{self.root_url}/sitemap.xml"]
        if self.robots_txt_exists and self.robot_parser.site_maps():
            sitemaps_to_check = self.robot_parser.site_maps() + sitemaps_to_check

        for sm_url in dict.fromkeys(sitemaps_to_check):
            self._parse_sitemap_xml(sm_url)
            if self.sitemap_xml_exists:
                break

    def _can_fetch(self, url: str) -> bool:
        if not self.robots_txt_exists:
            return True
        return self.robot_parser.can_fetch(self.user_agent, url)

    def _get_image_size_kb(self, img_url: str) -> Optional[float]:
        """Retrieves remote image file size in KB using HEAD Content-Length."""
        if img_url in self._image_size_cache:
            return self._image_size_cache[img_url]
        if not img_url.startswith(("http://", "https://")):
            self._image_size_cache[img_url] = None
            return None
        try:
            resp = self.session.head(img_url, timeout=5, allow_redirects=True)
            content_len = resp.headers.get("Content-Length")
            if content_len and content_len.isdigit():
                size_kb = round(int(content_len) / 1024.0, 1)
                self._image_size_cache[img_url] = size_kb
                return size_kb
        except requests.RequestException:
            pass
        self._image_size_cache[img_url] = None
        return None

    def _extract_page_data(self, url: str, depth: int) -> PageData:
        """Fetches a single URL and extracts comprehensive SEO metrics."""
        start_time = time.perf_counter()
        try:
            response = self.session.get(
                url,
                timeout=config.REQUEST_TIMEOUT,
                allow_redirects=True,
            )
            elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
            final_url = self._canonicalize_url(response.url)
            redirect_chain = [r.url for r in response.history]
            is_https = final_url.startswith("https://")
            in_sitemap = (url in self.sitemap_urls) or (final_url in self.sitemap_urls)

            content_type = response.headers.get("Content-Type", "").lower()
            if "text/html" not in content_type:
                return PageData(
                    url=url,
                    final_url=final_url,
                    status_code=response.status_code,
                    redirect_chain=redirect_chain,
                    depth=depth,
                    response_time_ms=elapsed_ms,
                    is_https=is_https,
                    in_sitemap=in_sitemap,
                    error_message=f"Non-HTML Content-Type: {content_type}",
                )

            soup = BeautifulSoup(response.text, "lxml")

            title_tag = soup.find("title")
            title = title_tag.get_text(strip=True) if title_tag else ""

            meta_desc = ""
            meta_robots = ""
            viewport = ""
            for meta in soup.find_all("meta"):
                name = (meta.get("name") or "").lower().strip()
                content = (meta.get("content") or "").strip()
                if name == "description":
                    meta_desc = content
                elif name == "robots":
                    meta_robots = content
                elif name == "viewport":
                    viewport = content

            canonical_tag = soup.find("link", rel=lambda x: x and "canonical" in [v.lower() for v in x])
            canonical_url = canonical_tag.get("href", "").strip() if canonical_tag else ""
            if canonical_url:
                canonical_url = urllib.parse.urljoin(final_url, canonical_url)

            h1_tags = [h.get_text(" ", strip=True) for h in soup.find_all("h1")]
            h2_tags = [h.get_text(" ", strip=True) for h in soup.find_all("h2")]
            h3_tags = [h.get_text(" ", strip=True) for h in soup.find_all("h3")]

            body_soup = BeautifulSoup(response.text, "lxml")
            for tag in body_soup(["script", "style", "noscript", "header", "footer", "nav"]):
                tag.decompose()
            visible_text = body_soup.get_text(" ", strip=True)
            words = [w for w in visible_text.split() if len(w) > 1]
            word_count = len(words)

            images = soup.find_all("img")
            missing_alt: List[str] = []
            oversized_images: List[Dict[str, float]] = []
            checked_img_count = 0

            for img in images:
                alt = img.get("alt")
                raw_src = img.get("src") or img.get("data-src") or ""
                if alt is None or alt.strip() == "":
                    missing_alt.append(raw_src or "inline/unknown")

                if raw_src and not raw_src.startswith("data:") and checked_img_count < config.MAX_IMAGE_SIZE_CHECKS_PER_PAGE:
                    abs_img_url = urllib.parse.urljoin(final_url, raw_src)
                    size_kb = self._get_image_size_kb(abs_img_url)
                    checked_img_count += 1
                    if size_kb is not None and size_kb > config.MAX_IMAGE_SIZE_KB:
                        oversized_images.append({"url": abs_img_url, "size_kb": size_kb})

            internal_links: Set[str] = set()
            external_links: Set[str] = set()
            for anchor in soup.find_all("a", href=True):
                href = anchor["href"].strip()
                if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
                    continue
                absolute_url = urllib.parse.urljoin(final_url, href)
                clean_link = self._canonicalize_url(absolute_url)
                if not clean_link.startswith(("http://", "https://")):
                    continue

                if self._is_internal_url(clean_link):
                    internal_links.add(clean_link)
                else:
                    external_links.add(clean_link)

            return PageData(
                url=url,
                final_url=final_url,
                status_code=response.status_code,
                redirect_chain=redirect_chain,
                depth=depth,
                response_time_ms=elapsed_ms,
                is_https=is_https,
                title=title,
                meta_description=meta_desc,
                meta_robots=meta_robots,
                viewport=viewport,
                canonical_url=canonical_url,
                h1_tags=h1_tags,
                h2_tags=h2_tags,
                h3_tags=h3_tags,
                word_count=word_count,
                total_images=len(images),
                missing_alt_images=missing_alt,
                oversized_images=oversized_images,
                internal_links=sorted(internal_links),
                external_links=sorted(external_links),
                in_sitemap=in_sitemap,
            )

        except requests.Timeout:
            return PageData(
                url=url, final_url=url, status_code=408, depth=depth,
                is_https=url.startswith("https://"), error_message="Request timed out"
            )
        except requests.ConnectionError as exc:
            return PageData(
                url=url, final_url=url, status_code=0, depth=depth,
                is_https=url.startswith("https://"), error_message=f"Connection error: {exc}"
            )
        except requests.RequestException as exc:
            return PageData(
                url=url, final_url=url, status_code=0, depth=depth,
                is_https=url.startswith("https://"), error_message=f"Request failed: {exc}"
            )

    def _compute_inbound_link_counts(self) -> None:
        """Populates inbound internal link counts across all crawled pages for orphan detection."""
        inbound_map: Dict[str, int] = {u: 0 for u in self.crawled_pages}
        for src_url, page in self.crawled_pages.items():
            for target_url in page.internal_links:
                if target_url in inbound_map and target_url != src_url:
                    inbound_map[target_url] += 1
        for url, count in inbound_map.items():
            self.crawled_pages[url].inbound_internal_count = count

    def _verify_external_links(self) -> None:
        all_external: Set[str] = set()
        for page in self.crawled_pages.values():
            all_external.update(page.external_links)

        for ext_url in list(all_external)[: config.MAX_EXTERNAL_LINK_CHECKS]:
            try:
                resp = self.session.head(
                    ext_url, timeout=config.REQUEST_TIMEOUT, allow_redirects=True
                )
                if resp.status_code in (403, 405):
                    resp = self.session.get(
                        ext_url, timeout=config.REQUEST_TIMEOUT, allow_redirects=True, stream=True
                    )
                self.external_link_statuses[ext_url] = resp.status_code
            except requests.RequestException:
                self.external_link_statuses[ext_url] = 0

    def crawl(
        self,
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
    ) -> Dict[str, PageData]:
        """Executes BFS crawl starting from base_url and seeds unlinked sitemap URLs for orphan detection."""
        self.check_robots_and_sitemap()

        queue = deque([(self.base_url, 0)])
        visited: Set[str] = {self.base_url}

        for sm_url in list(self.sitemap_urls)[:10]:
            if self._is_internal_url(sm_url) and sm_url not in visited and self._is_crawlable_asset(sm_url):
                visited.add(sm_url)
                queue.append((sm_url, 1))

        while queue and len(self.crawled_pages) < self.max_pages:
            current_url, depth = queue.popleft()

            if not self._can_fetch(current_url):
                continue

            if progress_callback:
                progress_callback(len(self.crawled_pages) + 1, self.max_pages, current_url)

            page_data = self._extract_page_data(current_url, depth)
            self.crawled_pages[current_url] = page_data

            if depth < self.max_depth and page_data.status_code == 200:
                for link in page_data.internal_links:
                    if (
                        link not in visited
                        and self._is_crawlable_asset(link)
                        and len(visited) < self.max_pages * 2
                    ):
                        visited.add(link)
                        queue.append((link, depth + 1))

            if self.crawl_delay > 0 and queue and len(self.crawled_pages) < self.max_pages:
                time.sleep(self.crawl_delay)

        self._compute_inbound_link_counts()
        self._verify_external_links()
        return self.crawled_pages