# AI Outreach Tool

An automated email outreach system with AI-powered personalization and spin-tax variations to avoid spam filters.

## Features

- **AI-Powered Personalization**: Uses OpenAI to generate personalized email body text based on company context
- **Spin Tax Variations**: Creates 3 AI-generated variations of each email to improve deliverability
- **Human-in-the-loop**: Preview emails before sending with manual confirmation
- **Persistent Memory**: Tracks sent emails in database.json to avoid duplicates
- **Gmail SMTP Integration**: Sends via Gmail with app password authentication

## Setup

### Prerequisites
- Python 3.10+
- Gmail account with 2-Factor Authentication enabled
- Azure OpenAI API key (or modify for OpenAI)

### Installation

1. Clone the repository:
```bash
git clone https://github.com/YOUR-USERNAME/ai_outreach.git
cd ai_outreach
```

2. Create a virtual environment:
```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1  # Windows PowerShell
source .venv/bin/activate     # macOS/Linux
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Create a `.env` file with your credentials:
```env
AZURE_OPENAI_ENDPOINT=https://YOUR-RESOURCE-NAME.openai.azure.com/
AZURE_OPENAI_KEY=your-azure-openai-api-key-here
AZURE_OPENAI_DEPLOYMENT=gpt-4

GMAIL_EMAIL=your-email@gmail.com
GMAIL_PASSWORD=your-16-char-app-password

YOUR_NAME=Your Name
YOUR_SERVICE=Your Service
```

### Gmail App Password Setup

1. Enable 2-Factor Authentication on your Gmail account
2. Go to [myaccount.google.com/security](https://myaccount.google.com/security)
3. Create an "App password" for Mail on Windows
4. Copy the 16-character password to `.env`

## Usage

### Live Mode (sends emails)
```bash
python outreachtool.py
```

### Dry Run (preview only)
```bash
python outreachtool.py --dry-run
```

## Files

- `outreachtool.py` - Main orchestrator
- `sender.py` - Gmail SMTP email sender
- `personalisation.py` - AI personalization engine
- `companycontext.py` - Company context extraction
- `emailscraper.py` - Email address extraction
- `companies.csv` - Target company list
- `email_template.txt` - Email template with {{mustache}} syntax

## License

MIT
