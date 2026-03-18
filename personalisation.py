import os
import random
import json
from openai import AzureOpenAI

# ── System Prompt ─────────────────────────────────────────────────────────────
SYSTEM_PROMPT = (
    "I will provide a base email template. Your job is to identify the bracketed "
    "variables like [Company_Insight], [Pain_Point], [Value_Prop], [CTA] and fill "
    "these in using the data provided from the company's website. "
    "Do not change my core value proposition or my call to action. "
    "Keep the tone professional but punchy. "
    "Return ONLY the filled-in email text — no commentary, no labels, no extra lines."
)

SPIN_SYSTEM_PROMPT = (
    "You are an email copywriter. Given an email, produce exactly 3 slightly different "
    "versions of it. Each version must preserve the same meaning, subject line, and call to "
    "action — but vary sentence structure, word choices, and phrasing so spam filters see "
    "them as unique. "
    "Return a JSON object with this exact structure:\n"
    '{"variations": ["...version 1...", "...version 2...", "...version 3..."]}\n'
    "Do not include any other text outside the JSON."
)


def _get_client() -> tuple:
    """Return an (AzureOpenAI client, deployment_name) tuple."""
    client = AzureOpenAI(
        azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
        api_key=os.environ["AZURE_OPENAI_KEY"],
        api_version="2024-02-01",
    )
    deployment = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-4")
    return client, deployment


def _fill_mustache_tags(template: str, data: dict) -> str:
    """Replace {{tag}} placeholders with known values from data dict."""
    for key, value in data.items():
        template = template.replace("{{" + key + "}}", value or "")
    return template


def fill_ai_variables(template: str, company_name: str, company_context: str) -> str:
    """
    Step 1: Ask Azure OpenAI to fill in [Bracketed] variables in the template
    using data scraped from the company website.
    Returns the completed email body as a string.
    """
    client, deployment = _get_client()

    user_message = (
        f"Company Name: {company_name}\n"
        f"Company Context (from their website):\n{company_context[:1000]}\n\n"
        f"Base Email Template:\n{template}"
    )

    try:
        response = client.chat.completions.create(
            model=deployment,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user",   "content": user_message},
            ],
            max_tokens=600,
            temperature=0.7,
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        print(f"  [!] Azure OpenAI error (fill): {e}")
        return template  # Return unfilled template as fallback


def generate_spin_variations(filled_email: str) -> list[str]:
    """
    Step 2: Ask Azure OpenAI to produce 3 spin variations of the filled email
    to avoid spam filter detection. Returns a list of 3 strings.
    """
    client, deployment = _get_client()

    try:
        response = client.chat.completions.create(
            model=deployment,
            messages=[
                {"role": "system", "content": SPIN_SYSTEM_PROMPT},
                {"role": "user",   "content": filled_email},
            ],
            max_tokens=1200,
            temperature=0.85,
        )
        raw = response.choices[0].message.content.strip()
        data = json.loads(raw)
        variations = data.get("variations", [])
        if len(variations) == 3:
            return variations
    except Exception as e:
        print(f"  [!] Azure OpenAI error (spin): {e}. Using single version.")

    return [filled_email, filled_email, filled_email]


def generate_email(
    template: str,
    company_name: str,
    company_context: str,
    your_name: str,
    your_service: str,
    first_name: str = "",
) -> dict:
    """
    Full personalization pipeline:
    1. Replace {{mustache}} tags with known data
    2. Ask AI to fill [Bracketed] variables from company research
    3. Generate 3 spin variations

    Returns:
        {
            "subject": str,
            "variations": [str, str, str],   # 3 spin versions
            "selected": str                   # randomly chosen variation
        }
    """
    # ── Step 1: fill known {{tags}} ──────────────────────────────────────────
    mustache_data = {
        "first_name":    first_name or "there",
        "company_name":  company_name,
        "your_name":     your_name,
        "your_service":  your_service,
    }
    partially_filled = _fill_mustache_tags(template, mustache_data)

    # ── Step 2: AI fills [Bracketed] variables ────────────────────────────────
    print("  [~] AI filling [Bracketed] variables from company research...")
    filled = fill_ai_variables(partially_filled, company_name, company_context)

    # ── Step 3: generate 3 spin variations ───────────────────────────────────
    print("  [~] Generating 3 spin variations to avoid spam filters...")
    variations = generate_spin_variations(filled)

    # Pick a random variation for this send
    selected = random.choice(variations)

    # Build subject line
    subject = f"Quick question for {company_name}"

    return {
        "subject": subject,
        "variations": variations,
        "selected": selected,
    }