import re
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

EMAIL_REGEX = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
PHONE_REGEX = re.compile(r"(\+?\d[\d\s\-\(\)]{7,}\d)")
LINKEDIN_REGEX = re.compile(r"https?://(?:www\.)?linkedin\.com/(?:company|in)/[\w\-]+/?")

# Sub-paths to check for contact info
CONTACT_PATHS = ["/contact", "/contact-us", "/about", "/about-us", "/team", "/people", "/reach-us"]

def _fetch_page(url: str) -> str | None:
    """Fetch a page and return its text content, or None on failure."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        if resp.status_code == 200:
            return resp.text
    except Exception:
        pass
    return None


def _extract_emails(html: str, base_url: str) -> set:
    """Extract emails from page text and mailto: links."""
    emails = set()
    soup = BeautifulSoup(html, "html.parser")

    # mailto: links
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if href.startswith("mailto:"):
            email = href[7:].split("?")[0].strip()
            if EMAIL_REGEX.match(email):
                emails.add(email.lower())

    # Raw text regex scan
    text = soup.get_text(" ")
    for match in EMAIL_REGEX.findall(text):
        # Filter out common false positives like image filenames
        if "." in match.split("@")[-1] and not match.endswith((".png", ".jpg", ".gif", ".svg")):
            emails.add(match.lower())

    return emails


def _extract_phone(html: str) -> str | None:
    """Extract first phone number found on the page."""
    soup = BeautifulSoup(html, "html.parser")
    # Check tel: links first
    for a in soup.find_all("a", href=True):
        if a["href"].startswith("tel:"):
            return a["href"][4:].strip()
    # Regex sweep
    text = soup.get_text(" ")
    match = PHONE_REGEX.search(text)
    if match:
        candidate = match.group(0).strip()
        # Must have at least 7 digits
        if len(re.sub(r"\D", "", candidate)) >= 7:
            return candidate
    return None


def _extract_linkedin(html: str) -> str | None:
    """Extract first LinkedIn company/profile URL found."""
    soup = BeautifulSoup(html, "html.parser")
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if LINKEDIN_REGEX.match(href):
            return href
    # also search raw text
    text = soup.get_text(" ")
    match = LINKEDIN_REGEX.search(text)
    return match.group(0) if match else None


def _extract_contact_form(html: str, base_url: str) -> str | None:
    """Detect a contact form URL on the page."""
    soup = BeautifulSoup(html, "html.parser")
    for form in soup.find_all("form"):
        action = form.get("action", "")
        if action:
            return urljoin(base_url, action)
        # Formless page with contact inputs
        if form.find(["input", "textarea"]):
            return base_url
    return None


def scrape_contact_info(website: str) -> dict:
    """
    Main entry point. Scrapes a company website for contact information.

    Returns a dict:
    {
        "emails": ["email@example.com", ...],
        "phone": "+1 234 567 8901" | None,
        "linkedin": "https://linkedin.com/company/..." | None,
        "contact_form": "https://..." | None,
        "pages_checked": ["url1", "url2", ...]
    }
    """
    # Normalise URL
    if not website.startswith(("http://", "https://")):
        website = "https://" + website

    base = "{uri.scheme}://{uri.netloc}".format(uri=urlparse(website))

    all_emails: set = set()
    phone = None
    linkedin = None
    contact_form = None
    pages_checked: list = []

    def process(url: str):
        nonlocal phone, linkedin, contact_form
        html = _fetch_page(url)
        if html is None:
            return
        pages_checked.append(url)
        all_emails.update(_extract_emails(html, url))
        if phone is None:
            phone = _extract_phone(html)
        if linkedin is None:
            linkedin = _extract_linkedin(html)
        if contact_form is None:
            contact_form = _extract_contact_form(html, url)

    # Always check homepage
    process(website)

    # Check known contact/about sub-paths
    for path in CONTACT_PATHS:
        url = base + path
        if url not in pages_checked:
            process(url)
        # Stop early if we have emails
        if all_emails and phone:
            break

    return {
        "emails": sorted(all_emails),
        "phone": phone,
        "linkedin": linkedin,
        "contact_form": contact_form,
        "pages_checked": pages_checked,
    }
