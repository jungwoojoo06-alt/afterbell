#!/usr/bin/env python3
"""JD manual daily checker. Replays the rules from START_DATE using daily closes
from Yahoo Finance and prints today's status/signal. Stdlib only.
Usage: python3 -I jd_checker.py [--json]"""
import json, sys, urllib.request, datetime as dt

CONFIG = {
    "leader": "AAPL",            # #1 US stock by market cap (switch only in Normal mode)
    "start_date": "2026-12-18",  # rules apply from this close onward
    "capital_usd": 10000,  # example money
    "invested": False,           # False = still holding USD cash, waiting for a buy hint
    "tier": 0.025, "sell_step": 0.10, "rebound_tiers": 2, "crash": -0.03,
    # approximate shares outstanding (billions) for the #1 check; refresh quarterly
    "shares_b": {"AAPL": 14.7, "NVDA": 24.3, "MSFT": 7.43, "GOOGL": 12.1, "AMZN": 10.6, "META": 2.52, "AVGO": 4.7, "TSLA": 3.22},
}

def closes(sym, days=420):
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/%s?range=2y&interval=1d"
           % urllib.parse.quote(sym))
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    r = json.load(urllib.request.urlopen(req, timeout=30))["chart"]["result"][0]
    out = []
    for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]):
        if c is not None:
            d = dt.datetime.fromtimestamp(t + r["meta"]["gmtoffset"], dt.timezone.utc).date()
            out.append((d, c))
    # before the next session opens, Yahoo can blank the last close in the daily list; the quote still has it
    m = r["meta"]; q = dt.datetime.fromtimestamp(m["regularMarketTime"] + m["gmtoffset"], dt.timezone.utc)
    done = q.hour >= 16 or q.date() < (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=m["gmtoffset"])).date()
    if out and out[-1][0] < q.date() and done and m.get("regularMarketPrice"):
        out.append((q.date(), m["regularMarketPrice"]))
    # while the next session runs, that close can still be missing from the list; the day chart then names it as the previous close
    gaps = [dt.datetime.fromtimestamp(t + m["gmtoffset"], dt.timezone.utc).date() for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if c is None]
    today = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=m["gmtoffset"])).date()
    gaps = [g for g in gaps if g < today and g not in dict(out)]
    if gaps and max(gaps) > max(d for d, _ in out if d < today) and q.date() == today:
        u = "https://query1.finance.yahoo.com/v8/finance/chart/%s?range=1d&interval=5m" % urllib.parse.quote(sym)
        p = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30))["chart"]["result"][0]["meta"].get("chartPreviousClose")
        if p:
            out = sorted(out + [(max(gaps), p)])
    # drop today's bar if the US session is still open
    now = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=r["meta"]["gmtoffset"])
    if out and out[-1][0] == now.date() and now.hour < 16:
        out.pop()
    return out

def add_month(d, n):
    m = d.month - 1 + n; y = d.year + m // 12; m = m % 12 + 1
    import calendar
    return dt.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))

def intraday(sym, rng, itv):
    u = "https://query1.finance.yahoo.com/v8/finance/chart/%s?range=%s&interval=%s" % (urllib.parse.quote(sym), rng, itv)
    r = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30))["chart"]["result"][0]
    q = r["indicators"]["quote"][0]["close"]
    return [(dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), round(c, 2)) for t, c in zip(r.get("timestamp") or [], q) if c is not None]

def backtest(ix, st, C, cap):
    """Replays the JD rules over the whole price history, fully invested in the leader at the start.
    Leader is fixed (no #1 switches), so this is an approximation."""
    ixd = dict(ix); ret = {ix[i][0]: ix[i][1] / ix[i-1][1] - 1 for i in range(1, len(ix))}
    days = [d for d in sorted(st) if d in ret]
    d0 = days[0]; p0 = st[d0]; i0 = ixd[d0]
    sh = cap / p0; cash = 0.0; anchor = p0; base = sh; deepest = 0; mode = "NORMAL"; crashes = []; up = 0
    tier = lambda c: int(max(0.0, 1 - c / anchor) / C["tier"] + 1e-9)
    trades = [(str(d0), "Buy", round(p0, 2), round(sh, 4), "Start fully invested")]
    rows = [(str(d0), round(cap, 2), round(cap, 2), round(cap, 2), mode)]
    peak = {"jd": cap, "aapl": cap, "ix": cap}; mdd = {"jd": 0.0, "aapl": 0.0, "ix": 0.0}
    for d in days[1:]:
        c = st[d]; r = ret[d]; up = up + 1 if r > 0 else 0
        if r <= C["crash"]:
            crashes.append(d); recent = [x for x in crashes if x > add_month(d, -1)]
            mode = "PANIC" if (len(recent) >= 4 or mode == "PANIC") else "CRISIS"
            deepest = max(deepest, tier(c))
        elif mode in ("CRISIS", "PANIC"):
            exit_d = add_month(crashes[-1], 1 if mode == "CRISIS" else 2) + dt.timedelta(days=1)
            deepest = max(deepest, tier(c))
            if d >= exit_d or (mode == "PANIC" and up >= 8):
                mode = "NORMAL"
                if cash > 0.01:
                    n = cash / c; sh += n; trades.append((str(d), "Buy", round(c, 2), round(n, 4), "Crisis exit rebuy")); cash = 0.0
                base = sh; deepest = tier(c)
        else:
            t = tier(c)
            if cash > 0.01 and c >= anchor * (1 - C["tier"] * max(0, deepest - C["rebound_tiers"])):
                n = cash / c; sh += n; trades.append((str(d), "Buy", round(c, 2), round(n, 4), "2-line rebound rebuy")); cash = 0.0
                base = sh; deepest = t; mode = "NORMAL"
            elif t > deepest and sh > 0:
                n = min(sh, (t - deepest) * C["sell_step"] * base); sh -= n; cash += n * c
                trades.append((str(d), "Sell", round(c, 2), round(n, 4), "Grid line -%.1f%%" % (t * 2.5))); deepest = t; mode = "REBALANCING"
            if c > anchor and cash <= 0.01:
                anchor = c; deepest = 0; base = sh; mode = "NORMAL"
        v = {"jd": sh * c + cash, "aapl": cap / p0 * c, "ix": cap * ixd[d] / i0}
        for k in v:
            peak[k] = max(peak[k], v[k]); mdd[k] = min(mdd[k], v[k] / peak[k] - 1)
        rows.append((str(d), round(v["jd"], 2), round(v["aapl"], 2), round(v["ix"], 2), mode))
    last = rows[-1]
    return {"start": str(d0), "capital": cap, "rows": rows, "trades": trades,
            "final": {"jd": last[1], "aapl": last[2], "ix": last[3]},
            "max_dd": {k: round(x * 100, 2) for k, x in mdd.items()}}

def full_backtest(ix, C, px, cap):
    """Whole manual incl. Rule 6: start in the #1 stock; when #2 passes #1 at a close move 50% (50:50);
    when the new #1 leads by 10%+ move the rest. Grid/crisis signals use the #1 stock's price and
    apply to everything held. Market caps = close x today's share counts (approximate)."""
    S = C["shares_b"]; syms = list(S); ixd = dict(ix)
    ret = {ix[i][0]: ix[i][1] / ix[i-1][1] - 1 for i in range(1, len(ix))}
    days = [d for d in sorted(set.intersection(*[set(px[s]) for s in syms])) if d in ret]
    caps = lambda d: {s: px[s][d] * S[s] for s in syms}
    d0 = days[0]; c0 = caps(d0); L = max(c0, key=c0.get); L0 = L
    hold = {L: cap / px[L][d0]}; cash = 0.0; pend = None
    anchor = px[L][d0]; base = dict(hold); deepest = 0; mode = "NORMAL"; crashes = []; up = 0
    tier = lambda c: int(max(0.0, 1 - c / anchor) / C["tier"] + 1e-9)
    hi1y = lambda s, d: max(c for dd, c in px[s].items() if d - dt.timedelta(days=365) <= dd <= d)
    trades = [(str(d0), "Buy", round(px[L][d0], 2), round(hold[L], 4), "Start fully invested in %s" % L, L)]
    rows = [(str(d0), round(cap, 2), round(cap, 2), round(cap, 2), mode)]
    peak = {"jd": cap, "aapl": cap, "ix": cap}; mdd = {"jd": 0.0, "aapl": 0.0, "ix": 0.0}
    def move(a, b, frac, d, why):
        n = hold.get(a, 0) * frac
        if n <= 0: return
        hold[a] -= n; usd_ = n * px[a][d]; m = usd_ / px[b][d]; hold[b] = hold.get(b, 0) + m
        if hold[a] < 1e-9: del hold[a]
        trades.append((str(d), "Sell", round(px[a][d], 2), round(n, 4), why, a))
        trades.append((str(d), "Buy", round(px[b][d], 2), round(m, 4), why, b))
    def buy_all(d, why):
        nonlocal cash
        w = {k: base.get(k, 0) * px[k][d] for k in base} or {L: 1}
        tot = sum(w.values()) or 1
        for k, x in w.items():
            m = cash * x / tot / px[k][d]; hold[k] = hold.get(k, 0) + m
            trades.append((str(d), "Buy", round(px[k][d], 2), round(m, 4), why, k))
        cash = 0.0
    for d in days[1:]:
        r = ret[d]; up = up + 1 if r > 0 else 0; cp = caps(d); top = max(cp, key=cp.get)
        if pend is None and top != L and hold.get(L):
            move(L, top, 0.5, d, "#1 switch step 1: %s passed %s" % (top, L)); pend = top; base = dict(hold)
        elif pend is not None:
            if cp[pend] >= cp[L] * 1.10:
                move(L, pend, 1.0, d, "#1 switch step 2: %s leads by 10%%" % pend); L = pend; pend = None
                anchor = hi1y(L, d); deepest = tier(px[L][d]); base = dict(hold)
            elif cp[L] >= cp[pend] * 1.10:
                move(pend, L, 1.0, d, "%s back ahead by 10%%" % L); pend = None; base = dict(hold)
        c = px[L][d]
        if r <= C["crash"]:
            crashes.append(d); recent = [x for x in crashes if x > add_month(d, -1)]
            mode = "PANIC" if (len(recent) >= 4 or mode == "PANIC") else "CRISIS"; deepest = max(deepest, tier(c))
        elif mode in ("CRISIS", "PANIC"):
            exit_d = add_month(crashes[-1], 1 if mode == "CRISIS" else 2) + dt.timedelta(days=1)
            deepest = max(deepest, tier(c))
            if d >= exit_d or (mode == "PANIC" and up >= 8):
                mode = "NORMAL"
                if cash > 0.01: buy_all(d, "Crisis exit rebuy")
                base = dict(hold); deepest = tier(c)
        else:
            t = tier(c)
            if cash > 0.01 and c >= anchor * (1 - C["tier"] * max(0, deepest - C["rebound_tiers"])):
                buy_all(d, "2-line rebound rebuy"); base = dict(hold); deepest = t; mode = "NORMAL"
            elif t > deepest and hold:
                for k in list(hold):
                    n = min(hold[k], (t - deepest) * C["sell_step"] * base.get(k, hold[k]))
                    if n > 0:
                        hold[k] -= n; cash += n * px[k][d]
                        trades.append((str(d), "Sell", round(px[k][d], 2), round(n, 4), "Grid line -%.1f%%" % (t * 2.5), k))
                deepest = t; mode = "REBALANCING"
            if c > anchor and cash <= 0.01:
                anchor = c; deepest = 0; base = dict(hold); mode = "NORMAL"
        v = {"jd": cash + sum(n * px[k][d] for k, n in hold.items()), "aapl": cap / px[L0][d0] * px[L0][d], "ix": cap * ixd[d] / ixd[d0]}
        for k in v:
            peak[k] = max(peak[k], v[k]); mdd[k] = min(mdd[k], v[k] / peak[k] - 1)
        rows.append((str(d), round(v["jd"], 2), round(v["aapl"], 2), round(v["ix"], 2), mode))
    last = rows[-1]
    return {"start": str(d0), "capital": cap, "rows": rows, "trades": trades, "sym": L0, "full": True,
            "name": "Full rules with #1 switching", "holding_now": sorted(hold), "leader_now": L,
            "switches": len([t for t in trades if t[4].startswith("#1 switch")]) // 2,
            "final": {"jd": last[1], "aapl": last[2], "ix": last[3]},
            "max_dd": {k: round(x * 100, 2) for k, x in mdd.items()}}

def other_leader_backtests(ix, C, min_days=60):
    """For each other stock that was #1 (est. market cap) for a long stretch, backtest the rules on it:
    once for the stretch it was #1, once from that start to today."""
    px = {s: dict(closes(s)) for s in C["shares_b"]}
    out = [full_backtest(ix, C, px, C["capital_usd"])]
    days = sorted(set.intersection(*[set(v) for v in px.values()]))
    lead = [(d, max(px, key=lambda s: px[s][d] * C["shares_b"][s])) for d in days]
    runs = []; cur = None
    for d, s in lead:
        if cur and cur[0] == s: cur[2] = d; cur[3] += 1
        else: cur = [s, d, d, 1]; runs.append(cur)
    merged = []  # a stretch interrupted for 5 trading days or less counts as one
    for r in runs:
        if len(merged) >= 2 and merged[-2][0] == r[0] and merged[-1][3] <= 5:
            gap = merged.pop(); merged[-1][2] = r[2]; merged[-1][3] += gap[3] + r[3]
        else:
            merged.append(list(r))
    best = {}
    for s, a, b, n in merged:
        if s != C["leader"] and n >= min_days and n > best.get(s, (0,))[0]: best[s] = (n, a, b)
    for s, (n, a, b) in best.items():
        for end, label in ((b, "while it was #1"), (days[-1], "from then to today")):
            st = {d: c for d, c in px[s].items() if a <= d <= end}
            r = backtest([(d, c) for d, c in ix if d <= end], st, C, C["capital_usd"])
            r.update(sym=s, name="%s %s" % (s, label), window=[str(a), str(end)], lead_window=[str(a), str(b)], lead_days=n)
            out.append(r)
    return out

def run():
    import urllib.parse  # noqa
    C = CONFIG; start = dt.date.fromisoformat(C["start_date"])
    ix = closes("^IXIC"); st = dict(closes(C["leader"]))
    # anchor = highest close in the year before start
    hist = [c for d, c in st.items() if start - dt.timedelta(days=365) <= d <= start]
    anchor = max(hist)
    S = dict(mode="NORMAL", anchor=anchor, deepest=0, sold=0.0, crashes=[], up_streak=0)
    events = []
    def tier_of(c): return int(max(0.0, 1 - c / S["anchor"]) / C["tier"] + 1e-9)
    S["deepest"] = tier_of(st[max(d for d in st if d <= start)])  # lines already below at start: no sell
    prev = None
    for d, c in ix:
        if prev is None:
            prev = c; continue
        r = c / prev - 1; prev = c
        if d <= start:  # history before start: track crisis state only, no grid trades
            S["up_streak"] = S["up_streak"] + 1 if r > 0 else 0
            if r <= C["crash"]:
                S["crashes"].append(d)
                recent = [x for x in S["crashes"] if x > add_month(d, -1)]
                S["mode"] = "PANIC" if (len(recent) >= 4 or S["mode"] == "PANIC") else "CRISIS"
            elif S["mode"] in ("CRISIS", "PANIC"):
                last = S["crashes"][-1]
                if (S["mode"] == "CRISIS" and d >= add_month(last, 1) + dt.timedelta(days=1)) or \
                   (S["mode"] == "PANIC" and (d >= add_month(last, 2) + dt.timedelta(days=1) or S["up_streak"] >= 8)):
                    S["mode"] = "NORMAL"
            continue
        S["up_streak"] = S["up_streak"] + 1 if r > 0 else 0
        sc = st.get(d)
        if r <= C["crash"]:
            S["crashes"].append(d)
            recent = [x for x in S["crashes"] if x > add_month(d, -1)]
            new = "PANIC" if len(recent) >= 4 else ("PANIC" if S["mode"] == "PANIC" else "CRISIS")
            if S["mode"] != new:
                events.append((d, f"IXIC {r:+.2%}: enter {new} mode. Stop the rebalancing table."))
            else:
                events.append((d, f"IXIC {r:+.2%}: another -3% day ({len(recent)} in last month)."))
            S["mode"] = new; continue
        if S["mode"] in ("CRISIS", "PANIC"):
            last = S["crashes"][-1]
            done = (d >= add_month(last, 1) + dt.timedelta(days=1)) if S["mode"] == "CRISIS" else \
                   (d >= add_month(last, 2) + dt.timedelta(days=1) or S["up_streak"] >= 8)
            if done:
                events.append((d, f"{S['mode']} over: rebuy {C['leader']} with all cash ({S['sold']:.0%} of position)."))
                S.update(mode="NORMAL", sold=0.0)
                if sc: S["deepest"] = tier_of(sc)
            continue
        if sc is None: continue
        if sc > S["anchor"]:
            if S["sold"] > 0:
                events.append((d, f"New high close: rebuy with all cash ({S['sold']:.0%})."))
            S.update(anchor=sc, deepest=0, sold=0.0, mode="NORMAL"); continue
        t = tier_of(sc)
        if t > S["deepest"]:
            n = t - S["deepest"]; amt = min(n * C["sell_step"], 1 - S["sold"])
            S["sold"] += amt; S["deepest"] = t; S["mode"] = "REBALANCING"
            events.append((d, f"{C['leader']} closed {sc/S['anchor']-1:+.2%} from high (line -{t*2.5:.1f}%): SELL {amt:.0%} of starting position. Cash now {S['sold']:.0%}."))
        elif S["sold"] > 0 and t <= S["deepest"] - C["rebound_tiers"]:
            events.append((d, f"{C['leader']} bounced 2 tiers to line -{t*2.5:.1f}%: REBUY with all cash ({S['sold']:.0%})."))
            S.update(sold=0.0, deepest=t, mode="NORMAL")
    last_d, last_ix = ix[-1]; ix_r = last_ix / ix[-2][1] - 1
    ld = max(st); lc = st[ld]
    t = tier_of(lc)
    caps = {}
    for k, sh in C["shares_b"].items():
        try: caps[k] = closes(k)[-1][1] * sh / 1000
        except Exception: pass
    top = max(caps, key=caps.get) if caps else C["leader"]
    # #1 switch rule (closing market caps): flip -> switch 50%; gap >= 10% -> switch the rest; gap only narrowed -> no trade
    ranked = sorted(caps, key=caps.get, reverse=True)
    switch = {"rank": ranked[:3], "stage": 0, "gap_pct": None, "text": ""}
    if len(ranked) >= 2:
        first, second = ranked[0], ranked[1]
        gap = (caps[first] / caps[second] - 1) * 100
        switch["gap_pct"] = round(gap, 2)
        if first != C["leader"]:
            switch["stage"] = 2 if gap >= 10 else 1
            switch["new"] = first
            switch["text"] = (f"STAGE 2: {first} leads by {gap:.1f}% (10%+). Sell the remaining 50% of {C['leader']} and move 100% into {first}."
                              if gap >= 10 else
                              f"STAGE 1: {first} passed {C['leader']} at the close (gap {gap:.1f}%). Sell 50% of {C['leader']} and buy {first}, hold 50:50.")
        else:
            lead_gap = gap
            switch["text"] = (f"{second} is within {lead_gap:.1f}% of {C['leader']} but hasn't passed it. No trade." if lead_gap < 10
                              else f"{C['leader']} leads {second} by {lead_gap:.1f}%.")
    rep_switch = switch
    rep = {
        "date": str(last_d), "mode": S["mode"], "ixic_close": round(last_ix, 2), "ixic_change": round(ix_r * 100, 2),
        "leader": C["leader"], "leader_close": round(lc, 2), "anchor": round(S["anchor"], 2),
        "from_high_pct": round((lc / S["anchor"] - 1) * 100, 2),
        "next_sell_line": round(S["anchor"] * (1 - C["tier"] * (max(t, S["deepest"]) + 1)), 2),
        "rebuy_line": round(S["anchor"] * (1 - C["tier"] * (S["deepest"] - 2)), 2) if S["sold"] > 0 else None,
        "cash_pct_of_start": round(S["sold"] * 100), "cash_usd_est": round(S["sold"] * C["capital_usd"]),
        "neg3_days": [str(x) for x in S["crashes"]],
        "approx_caps_tn": {k: round(v, 2) for k, v in caps.items()},
        "possible_new_leader": top if top != C["leader"] else None,
        "switch": rep_switch,
        "today_signals": [e for dd, e in events if dd == last_d],
        "all_signals": [f"{dd}: {e}" for dd, e in events],
    }
    try:
        vix = closes("^VIX")[-1][1]
    except Exception:
        vix = None
    rep["vix"] = round(vix, 2) if vix else None
    if not C["invested"]:
        hints = []
        if vix is not None and vix <= 15: hints.append(f"VIX {vix:.2f} is 15 or below")
        if lc >= S["anchor"]: hints.append(f"{C['leader']} closed at a new high")
        rep["buy_hints"] = hints
    # extras for the dashboard
    ixr = [(str(ix[i][0]), round(ix[i][1], 2), round((ix[i][1] / ix[i-1][1] - 1) * 100, 2)) for i in range(max(1, len(ix) - 260), len(ix))]
    rep["ixic_recent"] = ixr
    sd = sorted(st)
    rep["leader_recent"] = [(str(d), round(st[d], 2)) for d in sd[-260:]]
    try:
        vx = closes("^VIX")
        rep["vix_recent"] = [(str(d), round(c, 2)) for d, c in vx[-260:]]
    except Exception:
        rep["vix_recent"] = []
    rep["grid"] = [round(S["anchor"] * (1 - C["tier"] * k), 2) for k in range(1, 11)]
    rep["deepest_tier"] = S["deepest"]
    rep["capital_usd"] = C["capital_usd"]; rep["invested"] = C["invested"]
    rep["neg3_last_month"] = len([x for x in S["crashes"] if x > add_month(last_d, -1)])
    live = {}
    for sym in ("^IXIC", C["leader"], "^VIX"):
        try:
            u = "https://query1.finance.yahoo.com/v8/finance/chart/%s?range=1d&interval=5m" % urllib.parse.quote(sym)
            m = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30))["chart"]["result"][0]["meta"]
            live[sym] = {"price": m["regularMarketPrice"], "prev": m.get("chartPreviousClose"), "time": dt.datetime.fromtimestamp(m["regularMarketTime"], dt.timezone.utc).isoformat()}
        except Exception:
            pass
    rep["live"] = live
    li = live.get("^IXIC") or {}
    try:
        fresh = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(li["time"])).total_seconds() < 1800
        chg = (li["price"] / li["prev"] - 1) * 100
        rep["ixic_intraday"] = {"change": round(chg, 2), "open": fresh}
        if fresh and chg <= -2.5:
            rep["intraday_warning"] = ("Nasdaq Composite is %.2f%% right now. If it closes at -3%% or worse, crisis mode restarts and the rebuy date moves out by 1 month + 1 day." % chg)
    except Exception:
        pass
    watch = []
    for sym in [C["leader"], "^IXIC", "^VIX", "NVDA", "ANT", "MSFT", "GOOGL", "AMZN"]:
        try:
            u = "https://query1.finance.yahoo.com/v8/finance/chart/%s?range=1d&interval=5m" % urllib.parse.quote(sym)
            m = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30))["chart"]["result"][0]["meta"]
            watch.append({"sym": sym, "name": m.get("longName") or m.get("shortName") or sym, "price": m.get("regularMarketPrice"),
                          "prev": m.get("chartPreviousClose"), "vol": m.get("regularMarketVolume"),
                          "lo52": m.get("fiftyTwoWeekLow"), "hi52": m.get("fiftyTwoWeekHigh")})
        except Exception:
            pass
    rep["watch"] = watch
    rep["shares_b"] = C["shares_b"]
    try:
        rep["intraday"] = {sym: {"d1": intraday(sym, "1d", "5m"), "w1": intraday(sym, "5d", "30m")} for sym in (C["leader"], "^IXIC", "^VIX")}
    except Exception:
        rep["intraday"] = {}
    try:
        rep["backtest"] = backtest(ix, st, C, C["capital_usd"])
        rep["backtest"].update(sym=C["leader"], name="%s, last 2 years" % C["leader"])
        rep["backtests"] = [rep["backtest"]] + other_leader_backtests(ix, C)
    except Exception as e:
        rep["backtest"] = {"error": str(e)}
    rep["generated_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    if S["mode"] in ("CRISIS", "PANIC") and S["crashes"]:
        lc_ = S["crashes"][-1]
        rep["crisis_exit_date"] = str(add_month(lc_, 1 if S["mode"] == "CRISIS" else 2) + dt.timedelta(days=1))
        rep["ixic_up_streak"] = S["up_streak"]
    return rep

if __name__ == "__main__":
    import urllib.parse
    rep = run()
    if "--dbfile" in sys.argv:  # writes {"json": "..."} for the JD tracker page's db doc jd/latest
        out = sys.argv[sys.argv.index("--dbfile") + 1]
        with open(out, "w") as f: json.dump({"json": json.dumps(rep)}, f)
    if "--json" in sys.argv:
        print(json.dumps(rep, indent=2)); sys.exit()
    if rep.get("intraday_warning"): print("INTRADAY WARNING: " + rep["intraday_warning"])
    print(f"JD check for {rep['date']} close  |  Mode: {rep['mode']}")
    print(f"IXIC {rep['ixic_close']} ({rep['ixic_change']:+}%)")
    print(f"{rep['leader']} {rep['leader_close']}  |  high {rep['anchor']}  ({rep['from_high_pct']:+}%)")
    print(f"Next sell line: {rep['next_sell_line']}" + (f"  |  Rebuy line: {rep['rebuy_line']}" if rep['rebuy_line'] else ""))
    print(f"Cash from sells: {rep['cash_pct_of_start']}% (~${rep['cash_usd_est']})")
    if rep.get("crisis_exit_date"): print(f"Crisis exit if no -3% day until: {rep['crisis_exit_date']}")
    if not CONFIG["invested"]:
        print(f"NOT INVESTED YET (holding ${CONFIG['capital_usd']} USD). VIX {rep['vix']}.")
        if rep["mode"] in ("CRISIS", "PANIC"):
            print(f"{rep['mode']} MODE: rules say keep the USD and don't buy bounces. Rebuy signal comes at the crisis exit date if no new -3% day.")
        else:
          print("BUY HINT: " + ("; ".join(rep["buy_hints"]) + " -> consider buying " + rep["leader"] if rep["buy_hints"] else "none today, keep waiting"))
        print("(Grid lines below are shown for reference; sell signals apply once you're invested.)")
    print("TODAY: " + ("; ".join(rep["today_signals"]) or ("No action. Hold." if CONFIG["invested"] else "No action. Keep waiting in USD.")))
    sw = rep["switch"]
    print(("SWITCH RULE: " if sw["stage"] else "#1 WATCH: ") + sw["text"] + " (market caps estimated from closes and share counts; confirm before trading)")
