#!/usr/bin/env python3
"""
outreachtool.py — AI Outreach Orchestrator (v2)

Features:
  - Prompts you to enter / confirm an email template at startup
  - Uses {{mustache}} + [Bracketed] AI variable system
  - Human-in-the-loop: preview before every send
  - Spin tax: 3 AI-generated variations cycled to avoid spam filters
  - Persistent memory in database.json

Usage:
    python outreachtool.py            # Live mode
    python outreachtool.py --dry-run  # Preview only — no emails sent
"""

import argparse
import csv
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

from companycontext import get_company_context
from emailscraper import scrape_contact_info
from personalisation import generate_email
from sender import send_email

# ── Paths ─────────────────────────────────────────────────────────────────────
BASE_DIR       = Path(__file__).parent
COMPANIES_CSV  = BASE_DIR / "companies.csv"
DATABASE_JSON  = BASE_DIR / "database.json"
TEMPLATE_FILE  = BASE_DIR / "email_template.txt"

# ── Colours (for terminal readability) ───────────────────────────────────────
CYAN   = "\033[96m"
GREEN  = "\033[92m"
YELLOW = "\033[93m"
RED    = "\033[91m"
BOLD   = "\033[1m"
RESET  = "\033[0m"

def _print_header(text): print(f"\n{BOLD}{CYAN}{'─'*60}{RESET}\n{BOLD}{CYAN}  {text}{RESET}\n{CYAN}{'─'*60}{RESET}")
def _print_ok(text):     print(f"  {GREEN}✓{RESET}  {text}")
def _print_warn(text):   print(f"  {YELLOW}⚠{RESET}  {text}")
def _print_err(text):    print(f"  {RED}✗{RESET}  {text}")
def _print_info(text):   print(f"  {CYAN}~{RESET}  {text}")

# ── Database helpers ──────────────────────────────────────────────────────────
def load_db() -> dict:
    if DATABASE_JSON.exists() and DATABASE_JSON.stat().st_size > 0:
        with open(DATABASE_JSON, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"contacted": [], "no_email_found": [], "emails_found": {}}

def save_db(db: dict) -> None:
    with open(DATABASE_JSON, "w", encoding="utf-8") as f:
        json.dump(db, f, indent=2, ensure_ascii=False)

# ── CSV loader ────────────────────────────────────────────────────────────────
def load_companies() -> list[dict]:
    if not COMPANIES_CSV.exists() or COMPANIES_CSV.stat().st_size == 0:
        _print_err("companies.csv is empty or missing. Add companies first.")
        sys.exit(1)
    companies = []
    with open(COMPANIES_CSV, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            companies.append({k.strip().lower(): v.strip() for k, v in row.items()})
    return companies

# ── Template management ───────────────────────────────────────────────────────
def load_or_prompt_template() -> str:
    """
    Load email_template.txt if it exists, otherwise prompt the user to
    paste their template. Always offer the option to edit before continuing.
    """
    _print_header("EMAIL TEMPLATE SETUP")

    # Load existing template
    if TEMPLATE_FILE.exists() and TEMPLATE_FILE.stat().st_size > 0:
        with open(TEMPLATE_FILE, "r", encoding="utf-8") as f:
            existing = f.read()
        print(f"\n{BOLD}Current template (email_template.txt):{RESET}\n")
        _display_template(existing)
        print()
        choice = input(
            f"  Use this template? {BOLD}[Y]{RESET}es / {BOLD}[E]{RESET}dit / "
            f"{BOLD}[N]{RESET}ew  → "
        ).strip().upper()

        if choice == "Y" or choice == "":
            return existing
        elif choice == "E":
            return _open_editor(existing)
        # Fall through to new template entry
    else:
        print("\n  No email_template.txt found.\n")

    # Prompt for a new template
    return _enter_new_template()


def _display_template(template: str):
    """Print template with line numbers."""
    for i, line in enumerate(template.splitlines(), 1):
        print(f"  {CYAN}{i:>2}{RESET}  {line}")


def _enter_new_template() -> str:
    """Prompt the user to paste a multi-line email template."""
    print(
        f"\n{BOLD}Paste your email template below.{RESET}\n"
        "  Use:\n"
        f"    {YELLOW}{{{{first_name}}}}{RESET}      → contact's first name\n"
        f"    {YELLOW}{{{{company_name}}}}{RESET}    → company name\n"
        f"    {YELLOW}{{{{your_name}}}}{RESET}       → your name (from .env)\n"
        f"    {YELLOW}{{{{custom_hook}}}}{RESET}     → custom hook (from .env, optional)\n"
        f"    {YELLOW}[Company_Insight]{RESET}   → AI fills from company website\n"
        f"    {YELLOW}[Pain_Point]{RESET}        → AI fills relevant pain point\n"
        f"    {YELLOW}[Value_Prop]{RESET}        → AI fills your value proposition\n"
        f"    {YELLOW}[CTA]{RESET}               → AI fills a closing call to action\n"
        "\n  When done, type {BOLD}END{RESET} on a new line and press Enter.\n"
    )

    lines = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if line.strip().upper() == "END":
            break
        lines.append(line)

    template = "\n".join(lines).strip()
    if not template:
        _print_warn("Empty template entered. Loading default template instead.")
        template = _default_template()

    # Save for next run
    with open(TEMPLATE_FILE, "w", encoding="utf-8") as f:
        f.write(template)
    _print_ok("Template saved to email_template.txt")
    return template


def _open_editor(existing: str) -> str:
    """Let user retype the template (simple line-by-line edit flow)."""
    print("\n  Re-enter your full template (type END when done):\n")
    return _enter_new_template()


def _default_template() -> str:
    return (
        "Hi {{first_name}},\n\n"
        "I was looking at {{company_name}} and noticed [Company_Insight].\n\n"
        "A lot of companies in your space struggle with [Pain_Point].\n\n"
        "[Value_Prop]\n\n"
        "[CTA]\n\n"
        "Best,\n{{your_name}}"
    )

# ── Human-in-the-loop preview ─────────────────────────────────────────────────
def human_review(
    company: str,
    email_to: str,
    subject: str,
    selected_body: str,
    variations: list[str],
    dry_run: bool,
) -> tuple[bool, str]:
    """
    Show the AI-generated email preview and ask for approval.

    Returns (approved: bool, final_body: str)
    """
    _print_header(f"PREVIEW — {company}")
    print(f"\n  {BOLD}To      :{RESET} {email_to}")
    print(f"  {BOLD}Subject :{RESET} {subject}")
    print(f"\n  {BOLD}Body (Variation selected):{RESET}\n")
    for line in selected_body.splitlines():
        print(f"    {line}")

    if dry_run:
        print(f"\n  {YELLOW}[DRY RUN]{RESET} — No email will be sent.")
        input("  Press Enter to continue to next company...")
        return False, selected_body

    print(f"\n  {BOLD}Options:{RESET}")
    print("    [Y] Approve & send this version")
    print("    [1] Send variation 1")
    print("    [2] Send variation 2")
    print("    [3] Send variation 3")
    print("    [V] View all 3 variations")
    print("    [S] Skip this company")
    print("    [Q] Quit tool")

    while True:
        choice = input(f"\n  → ").strip().upper()

        if choice in ("Y", ""):
            return True, selected_body

        elif choice in ("1", "2", "3"):
            idx = int(choice) - 1
            if idx < len(variations):
                chosen = variations[idx]
                print(f"\n  {GREEN}Using variation {choice}:{RESET}")
                for line in chosen.splitlines():
                    print(f"    {line}")
                confirm = input("\n  Confirm send? [Y/N] → ").strip().upper()
                if confirm == "Y":
                    return True, chosen
            else:
                _print_warn(f"Variation {choice} not available.")

        elif choice == "V":
            for i, v in enumerate(variations, 1):
                print(f"\n  {CYAN}── Variation {i} ──{RESET}")
                for line in v.splitlines():
                    print(f"    {line}")

        elif choice == "S":
            _print_warn("Skipping this company.")
            return False, selected_body

        elif choice == "Q":
            print("\n  Exiting tool. database.json has been saved.")
            sys.exit(0)

        else:
            print("  Invalid choice. Try Y / 1 / 2 / 3 / V / S / Q")


# ── Per-company pipeline ──────────────────────────────────────────────────────
def process_company(company: dict, template: str, db: dict, dry_run: bool) -> None:
    name    = company.get("company_name", "Unknown").strip()
    website = company.get("website", "").strip()
    contact = company.get("contact_name", "").strip()

    print(f"\n{'='*60}")
    _print_info(f"Company : {BOLD}{name}{RESET}")
    _print_info(f"Website : {website}")

    if not website:
        _print_err("No website provided — skipping.")
        return

    # Skip already contacted
    if name in db["contacted"]:
        _print_warn("Already contacted — skipping.")
        return

    # ── Scrape ───────────────────────────────────────────────────────────────
    _print_info("Scraping website for emails & contact info...")
    info     = scrape_contact_info(website)
    emails   = info["emails"]
    phone    = info["phone"]
    linkedin = info["linkedin"]
    form     = info["contact_form"]

    print(f"     Emails  : {emails or 'None found'}")
    print(f"     Phone   : {phone or '—'}")
    print(f"     LinkedIn: {linkedin or '—'}")
    print(f"     Form    : {form or '—'}")

    # Update DB with scraped data
    db["emails_found"][name] = {
        "emails": emails, "phone": phone, "linkedin": linkedin,
        "contact_form": form, "scraped_at": __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat(),
    }

    if not emails:
        _print_err(f"No email found for {name} — logged in no-email report.")
        existing = [e["company"] for e in db["no_email_found"]]
        if name not in existing:
            db["no_email_found"].append({
                "company": name, "website": website, "phone": phone,
                "linkedin": linkedin, "contact_form": form,
                "checked_at": datetime.utcnow().isoformat(),
            })
        return

    # ── Context ───────────────────────────────────────────────────────────────
    _print_info("Fetching company context...")
    context = get_company_context(website)

    # ── Personalisation ───────────────────────────────────────────────────────
    your_name    = os.environ.get("YOUR_NAME", "Your Name")
    your_service = os.environ.get("YOUR_SERVICE", "our service")

    result = generate_email(
        template=template,
        company_name=name,
        company_context=context,
        your_name=your_name,
        your_service=your_service,
        first_name=contact,
    )

    subject     = result["subject"]
    selected    = result["selected"]
    variations  = result["variations"]
    primary     = emails[0]

    # ── Human-in-the-loop ─────────────────────────────────────────────────────
    approved, final_body = human_review(
        company=name, email_to=primary,
        subject=subject, selected_body=selected,
        variations=variations, dry_run=dry_run,
    )

    if not approved:
        return

    # ── Send ──────────────────────────────────────────────────────────────────
    success = send_email(to_email=primary, subject=subject, body=final_body)
    if success:
        _print_ok(f"Email sent to {primary}")
        db["contacted"].append(name)
        db["emails_found"][name]["sent_to"] = primary
        db["emails_found"][name]["sent_at"]  = datetime.utcnow().isoformat()
    else:
        _print_err("Email send failed.")


# ── Final summary report ──────────────────────────────────────────────────────
def print_final_report(db: dict):
    _print_header("FINAL REPORT")

    print(f"\n{GREEN}{BOLD}✅ Contacted ({len(db['contacted'])}):{RESET}")
    for name in db["contacted"]:
        info = db["emails_found"].get(name, {})
        print(f"   • {name}  →  {info.get('sent_to', 'N/A')}")

    no_email = db["no_email_found"]
    print(f"\n{RED}{BOLD}❌ No Email Found ({len(no_email)}) — What They Have Instead:{RESET}")
    if no_email:
        for entry in no_email:
            alt = []
            if entry.get("phone"):    alt.append(f"📞 {entry['phone']}")
            if entry.get("linkedin"): alt.append(f"💼 {entry['linkedin']}")
            if entry.get("contact_form"): alt.append(f"📋 Form: {entry['contact_form']}")
            alt_str = "  |  ".join(alt) if alt else "No alternatives found"
            print(f"   • {BOLD}{entry['company']}{RESET}  ({entry['website']})")
            print(f"     {alt_str}")
    else:
        print("   (none)")

    print()


# ── Entry point ───────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="AI Outreach Tool v2")
    parser.add_argument("--dry-run", action="store_true",
                        help="Scrape + preview only — no emails sent.")
    args = parser.parse_args()

    mode = "DRY RUN" if args.dry_run else "LIVE"
    _print_header(f"AI OUTREACH TOOL  |  Mode: {mode}  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")

    # ── 1. Load companies first to see available industries ──────────────────
    companies_all = load_companies()
    industries = sorted(list(set(c.get("industry", "Other") for c in companies_all if c.get("industry"))))
    
    if industries:
        print(f"\n  {BOLD}Available Industries:{RESET} " + ", ".join(industries))
        industry_filter = input(f"\n  Which industry to target? (Enter for {BOLD}ALL{RESET}): ").strip()
    else:
        industry_filter = ""

    # Filter companies
    if industry_filter:
        companies = [c for c in companies_all if c.get("industry", "").lower() == industry_filter.lower()]
    else:
        companies = companies_all

    if not companies:
        _print_err(f"No companies found for industry: {industry_filter or 'ALL'}")
        sys.exit(0)

    # ── 2. Prompt for / confirm email template ────────────────────────────────
    # We always allow pasting a new template if they want, but show the current one
    template = load_or_prompt_template()

    # ── 3. Load database ──────────────────────────────────────────────────────
    db = load_db()

    print(f"\n  Loaded {BOLD}{len(companies)}{RESET} companies for {BOLD}{industry_filter or 'ALL'}{RESET} industry")
    print(f"  Previously contacted: {BOLD}{len(db['contacted'])}{RESET}")
    print()

    # ── 4. Process each company ───────────────────────────────────────────────
    for company in companies:
        process_company(company, template, db, dry_run=args.dry_run)
        save_db(db)  # Save after each company for resilience

    # ── 5. Final report ───────────────────────────────────────────────────────
    print_final_report(db)
    _print_ok("database.json updated. See you next run!\n")


if __name__ == "__main__":
    main()