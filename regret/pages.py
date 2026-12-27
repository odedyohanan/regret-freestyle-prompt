"""Look for a number on the real page.

WebFetch and WebSearch give us a text that an LLM wrote about a page, not the page. So a "quote" from there can be a
sentence of that LLM. Here plain code downloads the page and looks for the number. No LLM is involved.
"""
import ipaddress
import re
import socket
import urllib.request
from html.parser import HTMLParser
from urllib.parse import quote, urlsplit

ON_PAGE, NOT_ON_PAGE, UNREADABLE = "number is on the page", "number is NOT on the page", "page could not be read"
# ONS sends its tables as octet-stream
READABLE = ("text/html", "text/plain", "text/csv", "application/xhtml+xml", "application/octet-stream")
SECONDS, MAX_BYTES, AROUND = 15, 5_000_000, 250
ALMOST_EMPTY = 1500  # letters. Such a page is usually filled by a script in the browser, so we did not really read it
PERCENT = r"\s*(?:%|per\s?cent|процент)"


def check_address(url: str):
    """Only public web pages. A url comes from the web, so it must not lead into the user's own network."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("not a web address")
    for info in socket.getaddrinfo(parts.hostname, parts.port or 443, type=socket.SOCK_STREAM):
        if not ipaddress.ip_address(info[4][0].split("%")[0]).is_global:
            raise ValueError("not a public address")


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_address(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Words(HTMLParser):
    """The text of a page without scripts and styles."""

    def __init__(self):
        super().__init__()
        self.hidden, self.parts = 0, []

    def handle_starttag(self, tag, attrs):
        self.hidden += tag in ("script", "style")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def html_text(html: str) -> str:
    words = Words()
    words.feed(html)
    return " ".join(" ".join(words.parts).split())


def read_page(url: str) -> str | None:
    """The text of a page, or None if we cannot read it (robots are blocked, a PDF, no network)."""
    try:
        check_address(url)
        safe = quote(url, safe=":/?#[]@!$&'()*+,;=%~")  # some urls contain spaces or Russian letters
        request = urllib.request.Request(safe, headers={"User-Agent": "Mozilla/5.0 (compatible; page-check)"})
        with urllib.request.build_opener(SafeRedirect).open(request, timeout=SECONDS) as page:
            if page.headers.get_content_type() not in READABLE:
                return None
            raw = page.read(MAX_BYTES)
            if b"\0" in raw:  # not a text
                return None
            text = html_text(raw.decode(page.headers.get_content_charset() or "utf-8", errors="replace"))
            is_html = "html" in page.headers.get_content_type()  # a small table (csv) can be short and complete
            return None if not text or is_html and len(text) < ALMOST_EMPTY else text
    except (OSError, ValueError, LookupError):  # URLError and timeouts are OSError
        return None
    except Exception:  # a broken page must not stop a worker
        return None


def pattern(number: str) -> str:
    """15,000 must also match 15000 and 15 000, but not 115,000 or 15,000.5 or 15,0001. And 6% is not "6 April"."""
    percent = PERCENT if re.search(PERCENT, number) else ""
    whole, _, rest = re.sub(PERCENT, "", number).partition(".")
    whole = re.sub(r"\D", "", whole)
    groups = [whole[max(0, i - 3):i] for i in range(len(whole), 0, -3)][::-1]
    end = rf"[.,]{rest}" if rest else ""
    return rf"(?<![\d.,]){r'[,.\s]?'.join(groups)}{end}(?!\d|[.,]\d){percent}"


def find_number(number: str, near: str, text: str) -> str | None:
    """The piece of the page around the number, or None. If the number is there many times, take the place
    where the words of `near` are closest."""
    wanted = re.findall(rf"(?:\d+(?:[,\s]\d{{3}})+(?:\.\d+)?|\d+(?:\.\d+)?)(?:{PERCENT})?", number)
    if not wanted or not all(re.search(pattern(w), text) for w in wanted):
        return None
    words = {w for w in re.findall(r"\w{4,}", near.casefold()) if not w.isdigit()}

    def closeness(match):
        before = text[max(0, match.start() - AROUND):match.start()].casefold()
        after = text[match.end():match.end() + AROUND].casefold()
        steps = [min([len(before) - before.rfind(w) - len(w)] * (w in before) + [after.find(w)] * (w in after) + [AROUND]) for w in words]
        return sum(AROUND - s for s in steps)
    best = max(re.finditer(pattern(wanted[0]), text), key=closeness)
    return text[max(0, best.start() - AROUND):best.end() + AROUND]


def check_number(number: str, near: str, text: str | None) -> dict:
    if text is None:
        return {"check": UNREADABLE, "page_text": ""}
    piece = find_number(number, near, text)
    return {"check": ON_PAGE if piece else NOT_ON_PAGE, "page_text": piece or ""}
