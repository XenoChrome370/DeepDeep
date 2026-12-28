"""Optional web research: Bing search results plus readable page text.

DeepDeep remains fully usable offline; every function here fails soft and
returns empty results when the network or a website is unavailable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import List
from urllib.parse import parse_qs, quote_plus, urlparse
from urllib.request import Request, urlopen
import base64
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


def _decode_bing_url(href: str) -> str:
    """Bing wraps result links as /ck/a?...&u=a1<base64url>."""
    parsed = urlparse(href)
    if parsed.netloc.endswith("bing.com") and parsed.path.startswith("/ck/"):
        target = parse_qs(parsed.query).get("u", [""])[0]
        if target.startswith("a1"):
            target = target[2:]
        try:
            decoded = base64.urlsafe_b64decode(
                target + "=" * (-len(target) % 4)
            ).decode("utf-8", "ignore")
            if decoded.startswith("http"):
                return decoded
        except Exception:
            pass
    return href


class _BingParser(HTMLParser):
    """Collect organic results from Bing's `li.b_algo` blocks."""

    def __init__(self) -> None:
        super().__init__()
        self.results: List[SearchResult] = []
        self._current: SearchResult | None = None
        self._depth = 0
        self._in_title = False
        self._in_snippet = False

    def _flush(self) -> None:
        current = self._current
        self._current = None
        self._depth = 0
        self._in_title = False
        self._in_snippet = False
        if current:
            current.title = " ".join(current.title.split())
            current.snippet = " ".join(current.snippet.split())
            if current.title and current.url.startswith("http"):
                self.results.append(current)

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        classes = (attr.get("class") or "").split()
        if tag == "li" and "b_algo" in classes:
            self._flush()
            self._current = SearchResult("", "")
            self._depth = 1
            return
        if self._current is None:
            return
        if tag == "li":
            self._depth += 1
        elif tag == "h2" and not self._current.title and not self._current.url:
            self._in_title = True
        elif tag == "a" and self._in_title and not self._current.url:
            self._current.url = _decode_bing_url(attr.get("href") or "")
        elif (
            tag in {"p", "div"}
            and self._current.url
            and not self._current.snippet
            and (tag == "p" or any(c.startswith("b_lineclamp") or c == "b_caption" for c in classes))
        ):
            self._in_snippet = True

    def handle_endtag(self, tag):
        if self._current is None:
            return
        if tag == "h2":
            self._in_title = False
        elif tag in {"p", "div"}:
            self._in_snippet = False
        elif tag == "li":
            self._depth -= 1
            if self._depth <= 0:
                self._flush()

    def handle_data(self, data):
        if self._current is None:
            return
        if self._in_title:
            self._current.title += data
        elif self._in_snippet:
            self._current.snippet += data

    def finish(self) -> List[SearchResult]:
        self._flush()
        return self.results


def _is_relevant(result: SearchResult, query: str) -> bool:
    """Reject results that share no meaningful term with the query.

    Scraped search pages can be stale, region-mismatched, or tampered with by
    the network; checking term overlap keeps obviously wrong results out of
    the model's context.
    """
    terms = [t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) > 2]
    cjk = re.findall(r"[\u4e00-\u9fff]{2,}", query)
    if not terms and not cjk:
        return True
    haystack = f"{result.title} {result.snippet} {result.url}".lower()
    if any(term in haystack for term in terms):
        return True
    return any(part[:2] in haystack for part in cjk)


def _ddg_instant(query: str, limit: int = 4, timeout: float = 8.0) -> List[SearchResult]:
    """DuckDuckGo Instant Answer API — no key, JSON, good for definitions/topics."""
    import json

    try:
        raw = _get(
            "https://api.duckduckgo.com/?q=" + quote_plus(query) + "&format=json&no_html=1&skip_disambig=1",
            timeout=timeout,
        )
        data = json.loads(raw)
    except Exception:
        return []
    results: List[SearchResult] = []
    if data.get("AbstractText") and data.get("AbstractURL"):
        results.append(
            SearchResult(
                title=data.get("Heading") or query,
                url=data["AbstractURL"],
                snippet=data["AbstractText"],
            )
        )
    topics = list(data.get("RelatedTopics") or [])
    while topics and len(results) < limit:
        item = topics.pop(0)
        if isinstance(item, dict) and item.get("Topics"):
            topics.extend(item["Topics"])
            continue
        if isinstance(item, dict) and item.get("FirstURL") and item.get("Text"):
            text = item["Text"]
            results.append(
                SearchResult(
                    title=text.split(" - ", 1)[0][:90],
                    url=item["FirstURL"],
                    snippet=text,
                )
            )
    return results[:limit]


def _wikipedia(query: str, limit: int = 4, timeout: float = 10.0) -> List[SearchResult]:
    """Wikipedia search API (English, then Chinese for CJK queries)."""
    import json

    hosts = ["en.wikipedia.org"]
    if re.search(r"[\u4e00-\u9fff]", query):
        hosts = ["zh.wikipedia.org", "en.wikipedia.org"]
    for host in hosts:
        data = None
        for _attempt in range(2):
            try:
                raw = _get(
                    f"https://{host}/w/api.php?action=query&list=search&srsearch="
                    + quote_plus(query[:120])
                    + f"&format=json&srlimit={limit}",
                    timeout=timeout,
                )
                data = json.loads(raw)
                break
            except Exception:
                data = None
        if not data:
            continue
        results: List[SearchResult] = []
        for item in data.get("query", {}).get("search", [])[:limit]:
            title = item.get("title", "")
            if not title:
                continue
            snippet = re.sub(r"<[^>]+>", "", item.get("snippet", "")).strip()
            results.append(
                SearchResult(
                    title=title,
                    url=f"https://{host}/wiki/" + quote_plus(title.replace(" ", "_")),
                    snippet=snippet,
                )
            )
        if results:
            return results
    return []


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
        results = parser.finish()
    except Exception:
        results = parser.results
    relevant = [result for result in results if _is_relevant(result, query)]
    return relevant[:limit]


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
    if not results:
        results = _ddg_instant(query, limit=limit)
    if not results:
        results = _wikipedia(query, limit=limit)
    for result in results:
        result.text = fetch_readable(result.url)
    return Research(query=query, results=results)
