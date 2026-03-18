import smtplib
import os
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

GMAIL_SMTP_HOST = "smtp.gmail.com"
GMAIL_SMTP_PORT = 587


def send_email(
    to_email: str,
    subject: str,
    body: str,
    from_email: str | None = None,
    password: str | None = None,
) -> bool:
    """
    Send an email via Gmail SMTP.

    Args:
        to_email:   Recipient email address
        subject:    Email subject line
        body:       Plain-text email body
        from_email: Sender Gmail address (defaults to GMAIL_EMAIL env var)
        password:   Gmail App Password (defaults to GMAIL_PASSWORD env var)

    Returns:
        True on success, False on failure.
    """
    from_email = from_email or os.environ.get("GMAIL_EMAIL", "")
    password   = password   or os.environ.get("GMAIL_PASSWORD", "")

    if not from_email or not password:
        print("  [!] GMAIL_EMAIL or GMAIL_PASSWORD not set in .env")
        return False

    msg = MIMEMultipart("alternative")
    msg["Subject"]  = subject
    msg["From"]     = from_email
    msg["To"]       = to_email
    # Reply-To ensures responses land back in your Gmail inbox
    msg["Reply-To"] = from_email
    msg.attach(MIMEText(body, "plain"))

    try:
        with smtplib.SMTP(GMAIL_SMTP_HOST, GMAIL_SMTP_PORT) as server:
            server.ehlo()
            server.starttls()
            server.login(from_email, password)
            server.sendmail(from_email, to_email, msg.as_string())
        print(f"  [✓] Email sent to {to_email}")
        return True
    except smtplib.SMTPAuthenticationError:
        print(
            "  [!] Gmail authentication failed.\n"
            "      Make sure you are using a Gmail App Password, not your regular password.\n"
            "      Generate one at: https://myaccount.google.com/apppasswords"
        )
        return False
    except smtplib.SMTPException as e:
        print(f"  [!] SMTP error: {e}")
        return False
    except Exception as e:
        print(f"  [!] Unexpected error: {e}")
        return False