"""Optional web research: Bing search results plus readable page text.

DeepDeep remains fully usable offline; every function here fails soft and
returns empty results when the network or a website is unavailable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import List
from urllib.parse import parse_qs, quote_plus, unquote, urlparse
from urllib.request import Request, urlopen
import re

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str = ""
    text: str = ""


@dataclass
class Research:
    query: str
    results: List[SearchResult] = field(default_factory=list)


def _get(url: str, timeout: float, max_bytes: int | None = None) -> str:
    request = Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept-Language": "en-US,en;q=0.8,zh-CN;q=0.6",
        },
    )
    with urlopen(request, timeout=timeout) as response:
        raw = response.read(max_bytes) if max_bytes else response.read()
        charset = response.headers.get_content_charset() or "utf-8"
        return raw.decode(charset, errors="ignore")


def bing_reachable(timeout: float = 4.0) -> bool:
    try:
        _get("https://www.bing.com/", timeout=timeout, max_bytes=4096)
        return True
    except Exception:
        return False


class _BingParser(HTMLParser):
    """Collect organic results from Bing's `li.b_algo` blocks."""

    def __init__(self) -> None:
        super().__init__()
        self.results: List[SearchResult] = []
        self._in_algo = 0
        self._in_title = False
        self._in_snippet = False
        self._current: SearchResult | None = None
        self._title_parts: List[str] = []
        self._snippet_parts: List[str] = []

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        classes = (attr.get("class") or "").split()
        if tag == "li" and "b_algo" in classes:
            self._in_algo = 1
            self._current = SearchResult("", "")
            self._title_parts = []
            self._snippet_parts = []
            return
        if not self._in_algo:
            return
        if tag == "li":
            self._in_algo += 1
        elif tag == "h2" and self._current and not self._current.title:
            self._in_title = True
        elif tag == "a" and self._in_title and self._current and not self._current.url:
            href = attr.get("href") or ""
            parsed = urlparse(href)
            if parsed.netloc.endswith("bing.com") and parsed.path.startswith("/ck/"):
                target = parse_qs(parsed.query).get("u", [""])[0]
                target = target[2:] if target.startswith("a1") else target
                href = unquote(target) or href
            self._current.url = href
        elif tag in {"p", "div"} and self._current and self._current.url:
            if "b_lineclamp" in " ".join(classes) or tag == "p":
                self._in_snippet = True

    def handle_endtag(self, tag):
        if not self._in_algo:
            return
        if tag == "h2":
            self._in_title = False
        elif tag in {"p", "div"} and self._in_snippet:
            self._in_snippet = False
        elif tag == "li":
            self._in_algo -= 1
            if self._in_algo == 0 and self._current:
                current = self._current
                current.title = " ".join("".join(self._title_parts).split())
                current.snippet = " ".join("".join(self._snippet_parts).split())
                if current.title and current.url.startswith("http"):
                    self.results.append(current)
                self._current = None

    def handle_data(self, data):
        if not self._in_algo:
            return
        if self._in_title:
            self._title_parts.append(data)
        elif self._in_snippet:
            self._snippet_parts.append(data)


def search_bing(query: str, limit: int = 5, timeout: float = 8.0) -> List[SearchResult]:
    try:
        html = _get(
            "https://www.bing.com/search?q=" + quote_plus(query) + "&setlang=en&cc=us",
            timeout=timeout,
        )
    except Exception:
        return []
    parser = _BingParser()
    try:
        parser.feed(html)
    except Exception:
        return []
    return parser.results[:limit]


class _TextParser(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form"}
    BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr", "section", "article"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: List[str] = []
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip_depth += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip_depth:
            self.skip_depth -= 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip_depth:
            self.parts.append(data)


def fetch_readable(url: str, max_chars: int = 5000, timeout: float = 8.0) -> str:
    try:
        html = _get(url, timeout=timeout, max_bytes=2_000_000)
    except Exception:
        return ""
    parser = _TextParser()
    try:
        parser.feed(html)
    except Exception:
        pass
    text = "".join(parser.parts)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    return text[:max_chars]


def research(query: str, limit: int = 4) -> Research:
    results = search_bing(query, limit=limit)
    for result in results:
        result.text = fetch_readable(result.url)
    return Research(query=query, results=results)
