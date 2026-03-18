import requests
from bs4 import BeautifulSoup
from urllib.parse import urlparse, urljoin

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

# Try these sub-paths for richer context
CONTEXT_PATHS = ["/about", "/about-us", "/who-we-are", "/our-story", "/company"]


def get_company_context(url: str) -> str:
    """
    Fetch a brief text description of a company from their website.
    Checks the homepage first, then common 'about' sub-pages.
    Returns up to 1000 characters of descriptive text.
    """
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    base = "{uri.scheme}://{uri.netloc}".format(uri=urlparse(url))

    def _try_fetch(target_url: str) -> str | None:
        try:
            response = requests.get(target_url, headers=HEADERS, timeout=10)
            if response.status_code != 200:
                return None
            soup = BeautifulSoup(response.text, "html.parser")

            # Prefer meta description — most concise and accurate
            meta = soup.find("meta", attrs={"name": "description"})
            if meta and meta.get("content", "").strip():
                return meta["content"].strip()

            # Try og:description
            og_desc = soup.find("meta", property="og:description")
            if og_desc and og_desc.get("content", "").strip():
                return og_desc["content"].strip()

            # Fall back to first meaningful paragraph text
            paragraphs = soup.find_all("p")
            text_chunks = []
            for p in paragraphs:
                t = p.get_text(" ", strip=True)
                if len(t) > 40:
                    text_chunks.append(t)
                if sum(len(c) for c in text_chunks) >= 800:
                    break

            if text_chunks:
                return " ".join(text_chunks)[:1000]

            return None
        except Exception:
            return None

    # Try homepage first
    context = _try_fetch(url)
    if context:
        return context

    # Try about sub-pages
    for path in CONTEXT_PATHS:
        context = _try_fetch(base + path)
        if context:
            return context

    return "Company website not reachable or no description found."