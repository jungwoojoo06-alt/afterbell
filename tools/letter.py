"""Builds the morning email from the checker's report."""
import datetime as dt
import html

TRACKER = "https://jungwoojoo06-alt.github.io/afterbell/?me"
HKT = dt.timezone(dt.timedelta(hours=8))
# Colours: up = red, down = blue, danger = yellow, never green/red pairs.
UP, DOWN, WARN, INK, MUTED, LINE, HEAD, ACC = "#e03131", "#1c7ed6", "#ffd43b", "#1d2536", "#6b7280", "#e5e7eb", "#1d2536", "#8b93ff"
FONT = "-apple-system,'Helvetica Neue',Helvetica,Arial,sans-serif"

e = lambda s: html.escape(str(s), quote=True)

def pct(v):
    if v is None: return "-"
    arrow = "▲" if v > 0 else ("▼" if v < 0 else "")
    col = UP if v > 0 else (DOWN if v < 0 else MUTED)
    return f'<span style="color:{col};font-weight:600">{arrow} {v:+.2f}%</span>', f"{arrow} {v:+.2f}%"

def nice(d):
    return dt.date.fromisoformat(d).strftime("%a %d %b %Y")

MODE_TEXT = {
    "NORMAL": ("Normal", "The market is calm. The grid rules apply: sell 10% at each -2.5% line, buy back after +5%."),
    "CRISIS": ("Crisis", "Nasdaq had a -3% day recently. Rules say: hold your cash, don't buy bounces, wait for the rebuy day."),
    "PANIC": ("Panic", "Nasdaq had four -3% days in a month. Rules say: hold your cash and wait longer (2 months + 1 day)."),
}

def card(title, inner, bg="#ffffff", border=LINE):
    return (f'<tr><td style="padding:0 0 14px 0"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            f'style="background:{bg};border:1px solid {border};border-radius:4px"><tr><td style="padding:16px 18px">'
            + (f'<div style="font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:{MUTED};margin-bottom:8px">{e(title)}</div>' if title else "")
            + inner + '</td></tr></table></td></tr>')

def row(label, value, meaning):
    return (f'<tr><td style="padding:9px 0;border-top:1px solid {LINE};font-size:14px;color:{INK};width:34%">{label}</td>'
            f'<td style="padding:9px 8px;border-top:1px solid {LINE};font-size:14px;text-align:right;white-space:nowrap">{value}</td>'
            f'<td style="padding:9px 0 9px 12px;border-top:1px solid {LINE};font-size:13px;color:{MUTED}">{meaning}</td></tr>')

def shell(header_small, header_big, body):
    return (f'<!DOCTYPE html><html><body style="margin:0;padding:0;background:#f3f4f6">'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f3f4f6"><tr><td align="center" style="padding:20px 10px">'
            f'<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;font-family:{FONT};color:{INK}">'
            f'<tr><td style="background:{HEAD};padding:18px 20px;border-radius:4px 4px 0 0">'
            f'<div style="color:{ACC};font-size:12px;letter-spacing:.08em;text-transform:uppercase">{e(header_small)}</div>'
            f'<div style="color:#ffffff;font-size:20px;font-weight:700;margin-top:4px">{e(header_big)}</div></td></tr>'
            f'<tr><td style="height:14px"></td></tr>{body}'
            f'<tr><td style="padding:4px 0 14px 0"><a href="{TRACKER}" style="display:inline-block;background:{ACC};color:#ffffff;text-decoration:none;font-weight:600;font-size:14px;padding:11px 18px;border-radius:4px">Open my Afterbell</a></td></tr>'
            f'<tr><td style="font-size:12px;color:{MUTED};padding-bottom:20px">Signals only, based on your own rules. Not investment advice.</td></tr>'
            f'</table></td></tr></table></body></html>')

def todo_from(r):
    t = (r.get("today_signals") or [])
    if t: return "; ".join(str(x) for x in t)
    if not r.get("invested"):
        if r.get("mode") in ("CRISIS", "PANIC"):
            return "Nothing today. Keep waiting in USD."
        if r.get("buy_hints"):
            return "Buy hint: " + "; ".join(r["buy_hints"]) + ". Consider buying " + r.get("leader", "") + "."
        return "Nothing today. Keep waiting in USD."
    return "Nothing today. Hold."

def daily(r, events):
    today = dt.datetime.now(HKT).date()
    mode = r.get("mode", "NORMAL")
    mname, mtext = MODE_TEXT.get(mode, (mode.title(), ""))
    todo = todo_from(r)
    lead = r.get("leader", "AAPL")
    txt = []
    body = ""
    # 1. What to do
    act = bool(r.get("today_signals"))
    body += card("What to do today", f'<div style="font-size:22px;font-weight:700;line-height:1.3">{e(todo)}</div>',
                 bg=("#fff9db" if act else "#ffffff"), border=(WARN if act else LINE))
    txt += ["WHAT TO DO TODAY", todo, ""]
    # 2. Reminders
    tom = today + dt.timedelta(days=1)
    rem = [x for x in events if x.get("date") == str(today) and x.get("remind")]
    nxt = [x for x in events if x.get("date") == str(tom)]
    if rem or nxt:
        inner = ""
        for lab, lst in (("Today", rem), ("Tomorrow", nxt)):
            if not lst: continue
            inner += f'<div style="font-weight:700;font-size:14px;margin:6px 0 4px">{lab}</div>'
            txt.append(lab.upper())
            for x in sorted(lst, key=lambda x: x.get("time") or ""):
                tm = (x.get("time") or "").strip()
                inner += (f'<div style="font-size:14px;padding:3px 0">{e(tm + "  " if tm else "")}<b>{e(x.get("title",""))}</b>'
                          + (f' <span style="color:{MUTED}">· {e(x.get("note"))}</span>' if x.get("note") else "") + '</div>')
                txt.append(f"- {tm+' ' if tm else ''}{x.get('title','')}" + (f" ({x.get('note')})" if x.get("note") else ""))
            txt.append("")
        body += card("Your calendar", inner)
    # 3. Mode
    minner = f'<div style="font-size:18px;font-weight:700">{e(mname)} mode</div><div style="font-size:14px;color:{MUTED};margin-top:4px">{e(mtext)}</div>'
    txt += [f"MODE: {mname}", mtext]
    if r.get("crisis_exit_date"):
        ex = dt.date.fromisoformat(r["crisis_exit_date"])
        left = (ex - today).days
        minner += (f'<div style="margin-top:12px;font-size:15px">Rebuy day: <b>{e(nice(r["crisis_exit_date"]))}</b> '
                   f'<span style="color:{MUTED}">({left} days left)</span></div>'
                   f'<div style="font-size:13px;color:{MUTED};margin-top:2px">This date moves later if Nasdaq closes -3% or worse again.</div>')
        txt.append(f"Rebuy day: {nice(r['crisis_exit_date'])} ({left} days left). Moves later if Nasdaq closes -3% or worse again.")
        if mode == "PANIC" and r.get("ixic_up_streak"):
            minner += f'<div style="font-size:13px;color:{MUTED};margin-top:2px">Nasdaq up days in a row: {r["ixic_up_streak"]} (8 ends Panic mode early).</div>'
    body += card("Market mode", minner)
    txt.append("")
    # 4. Numbers
    ixh, ixt = pct(r.get("ixic_change"))
    fh, fht = pct(r.get("from_high_pct"))
    nsl = r.get("next_sell_line"); lc = r.get("leader_close") or 0
    gap = ((nsl / lc - 1) * 100) if (nsl and lc) else None
    rows = row("Nasdaq (last close)", f'{r.get("ixic_close"):,.2f}<br>{ixh}', "The market signal. A close of -3% or worse starts Crisis mode.")
    rows += row(f"{e(lead)} price", f'${lc:,.2f}<br>{fh}', f'Distance from its high of ${r.get("anchor"):,.2f}.')
    if nsl:
        rows += row("Next sell line", f'${nsl:,.2f}' + (f'<br><span style="color:{MUTED}">{gap:+.1f}% away</span>' if gap is not None else ""),
                    ("If invested, a close below this sells 10%." if not r.get("invested") else "A close below this sells 10%."))
    if r.get("rebuy_line"):
        rows += row("Buy-back line", f'${r["rebuy_line"]:,.2f}', "A close above this buys back with the cash raised.")
    v = r.get("vix")
    if v is not None:
        rows += row("VIX (fear index)", f'{v:.2f}', "15 or below is a buy hint (calm market).")
    sw = (r.get("switch") or {}).get("text")
    if sw:
        rows += row("#1 stock", e(lead), e(sw))
    if r.get("own"):
        rows += row("Your position", e(r["own"]), "From your private link. Bought or sold since? Save a new link in GitHub.")
    body += card(f"Numbers at the {nice(r['date'])} US close",
                 f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{rows}</table>')
    txt += [f"NUMBERS ({r['date']} US close)",
            f"Nasdaq {r.get('ixic_close')} {ixt}",
            f"{lead} ${lc} {fht} from high ${r.get('anchor')}",
            f"Next sell line ${nsl}" + (f" ({gap:+.1f}% away)" if gap is not None else ""),
            f"VIX {v}", r.get("own", ""), ""]
    if r.get("possible_new_leader"):
        body += card("Heads up", f'<div style="font-size:14px">{e(r["possible_new_leader"])}</div>', bg="#fff9db", border=WARN)
        txt += ["HEADS UP: " + str(r["possible_new_leader"]), ""]
    txt += ["Afterbell: " + TRACKER, "Signals only, based on your own rules. Not investment advice."]
    subj = f"Afterbell {today.strftime('%a %d %b')}: {todo} ({mname} mode)"
    big = f"{mname} mode" + (f" · {(dt.date.fromisoformat(r['crisis_exit_date']) - today).days} days to rebuy day" if r.get("crisis_exit_date") else "")
    return subj, shell(f"Afterbell daily check · {today.strftime('%a %d %b %Y')}", big, body), "\n".join(txt)
