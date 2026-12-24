"""Sends the morning email through your own Gmail. Does nothing until the two Gmail secrets exist.
Secrets: GMAIL_ADDRESS, GMAIL_APP_PASSWORD and, if you want your own position and dates in it, MY_LINK.
GitHub starts scheduled runs late or not at all, so the workflow tries many times after the close.
With --once this sends only when there is a close that has not been handled yet (see last-close.txt)."""
import base64
import datetime as dt
import json
import os
import smtplib
import sys
from email.message import EmailMessage

import checker
import letter

LAST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "last-close.txt")


def handled():
    try:
        with open(LAST) as f:
            return f.read().strip()
    except OSError:
        return ""


def mark(date):
    if date:
        with open(LAST, "w") as f:
            f.write(date + "\n")


def own_numbers(link):
    """cash, shares and calendar dates from a private link; the same sums as on the Assets page"""
    q = link.strip().split("#my=", 1)[1]
    x = json.loads(base64.urlsafe_b64decode(q + "=" * (-len(q) % 4)))
    cash, shares = x.get("cash"), 0.0
    cash = float(checker.CONFIG["capital_usd"] if cash is None else cash)
    for t in x.get("trades") or []:
        n = float(t["shares"]) * (1 if t["side"] == "buy" else -1)
        shares += n
        cash -= n * float(t["price"])
    return cash, shares, x.get("events") or []


def write():
    link, events, own = os.environ.get("MY_LINK", ""), [], ""
    if link:
        try:
            cash, shares, events = own_numbers(link)
            checker.CONFIG["invested"] = shares > 1e-9
            own = f"{shares:g} {checker.CONFIG['leader']} shares and ${cash:,.2f} USD" if shares > 1e-9 else f"Not invested yet: ${cash:,.2f} USD"
        except Exception:
            own = "Your private link could not be read"
    r = checker.run()
    if own:
        r["own"] = own
    return (*letter.daily(r, events), r["date"])


def main():
    once, date = "--once" in sys.argv, ""
    me, key = os.environ.get("GMAIL_ADDRESS", "").strip(), os.environ.get("GMAIL_APP_PASSWORD", "").replace(" ", "").strip()
    if not me or not key:
        print("Email not set up yet, skipped.")
        mark(dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"))
        return 0
    try:
        subject, page, text, date = write()
        if once and date == handled():
            print(f"Nothing new since the close of {date}, no email.")
            return 0
    except Exception as x:
        if once and dt.datetime.now(dt.timezone.utc).hour not in (3, 4):
            print("The prices could not be read, the next run tries again.")
            return 0
        subject = "Afterbell: today's check failed"
        text = f"The prices could not be read this morning ({type(x).__name__}). The website still shows the last numbers.\\n{letter.TRACKER}"
        page = None
    m = EmailMessage()
    m["Subject"], m["From"], m["To"] = subject, f"Afterbell <{me}>", me
    m.set_content(text)
    if page:
        m.add_alternative(page, subtype="html")
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as s:
            s.login(me, key)
            s.send_message(m)
    except smtplib.SMTPAuthenticationError:
        print("::error::Gmail refused the sign-in. Check GMAIL_ADDRESS and GMAIL_APP_PASSWORD.")
        return 1
    except Exception as x:
        print(f"::error::Email not sent: {type(x).__name__}")
        return 1
    # this log is public, so nothing personal is printed
    print("Email sent.")
    mark(date)
    return 0


if __name__ == "__main__":
    sys.exit(main())
