#!/usr/bin/env python3
"""Write snooker.json for the app's Snooker tab from World Snooker Tour's public website (wst.tv).

wst.tv builds its pages in the browser, so this opens them in headless Chromium (Playwright) the way a
visitor would: the home page for the live and upcoming events, then each event's Matches page.
No account or key needed. Times are read with the browser set to UTC.

Output: {"updated", "source", "events": {id: {n, v, c}}, "players": {id: {n, s}},
         "matches": [{id, e, r, bo, p1, p2, s1, s2, w, t, est, st, brk}]}
Matches from the previous file are kept for a few days so results stay visible after an event ends.
"""
import json, re, sys, datetime as dt
from playwright.sync_api import sync_playwright

OUT = 'snooker.json'
SITE = 'https://www.wst.tv'
BACK, AHEAD = 4, 9   # days of matches kept around today
DATE = r'(?:[A-Za-z]{3}\s+)?\d{1,2}\s+[A-Za-z]{3}\w*'
MONTHS = {m: i for i, m in enumerate('jan feb mar apr may jun jul aug sep oct nov dec'.split(), 1)}

# Reads the event cards on the home page ("Live and Upcoming Events")
EVENTS_JS = r"""() => [...document.querySelectorAll('a[href*="/matches/"]')].map(a => {
  let box = a; for (let i = 0; i < 6 && box.parentElement; i++) { box = box.parentElement; if (/\d{4}/.test(box.innerText) && box.innerText.split('\n').length > 3) break; }
  return { href: a.getAttribute('href'), lines: box.innerText.split('\n').map(s => s.trim()).filter(Boolean) };
})"""

# Reads every match card on an event's Matches page, with the round heading and section status above it
MATCHES_JS = r"""() => {
  const out = [];
  for (const a of document.querySelectorAll('a[href*="/match-centre/"]')) {
    let card = a.parentElement;
    while (card && !/\d{1,2}:\d{2}/.test(card.innerText)) card = card.parentElement;
    if (!card) continue;
    let round = '', status = '', n = card;
    while (n && !round) {          // nearest round heading before this card
      let p = n.previousElementSibling;
      while (p && !round) { const h = p.querySelector && (p.matches('h3') ? p : p.querySelector('h3')); if (h) { round = h.innerText.trim(); status = (p.innerText.split('\n')[0] || '').trim(); } p = p.previousElementSibling; }
      n = n.parentElement;
    }
    out.push({ id: a.getAttribute('href').split('/').pop(), round, status, lines: card.innerText.split('\n').map(s => s.trim()).filter(Boolean) });
  }
  return out;
}"""

def parse_range(text):
    # "Mon 14 Dec - Sun 20 Dec 2026" -> (date, date)
    m = re.search(r'(\d{1,2})\s+([A-Za-z]{3})\w*\s*(\d{4})?\s*[-–]\s*\w*\s*(\d{1,2})\s+([A-Za-z]{3})\w*\s+(\d{4})', text)
    if not m:
        return None
    d1, m1, y1, d2, m2, y2 = m.groups()
    y2 = int(y2); m1, m2 = MONTHS[m1.lower()], MONTHS[m2.lower()]
    y1 = int(y1) if y1 else (y2 - 1 if m1 > m2 else y2)
    return dt.date(y1, m1, int(d1)), dt.date(y2, m2, int(d2))

def match_time(lines, start):
    hhmm = next((l for l in lines if re.fullmatch(r'\d{1,2}:\d{2}', l)), None)
    dm = next((re.search(r'(\d{1,2})\s+([A-Za-z]{3})', l) for l in lines if re.fullmatch(DATE, l)), None)
    if not hhmm or not dm:
        return None
    mon = MONTHS[dm.group(2).lower()]
    year = start.year + (1 if mon < start.month else 0)
    h, mi = map(int, hhmm.split(':'))
    return dt.datetime(year, mon, int(dm.group(1)), h, mi, tzinfo=dt.timezone.utc)

def parse_card(c):
    lines = c['lines']
    live = any(re.fullmatch(r'live now', l, re.I) for l in lines)
    # header: time, date, "Match N", live flag; an upcoming card repeats the time between the players
    rest = [l for l in lines if not re.fullmatch(r'match centre|live now|live', l, re.I)]
    while rest and re.fullmatch(r'\d{1,2}:\d{2}|match\s*\d+|' + DATE, rest[0], re.I):
        rest = rest[1:]
    rest = [l for l in rest if not re.search(r'stream|watch|option|ticket|highlight', l, re.I)]
    s1 = s2 = None
    bo = 0
    fi = next((i for i, l in enumerate(rest) if re.fullmatch(r'frames', l, re.I)), None)
    if fi is not None:   # live card: "Frames 1 (7) 3 Points 45 5" between the players
        nums = rest[fi + 1:fi + 4]
        try:
            s1, s2 = int(nums[0]), int(nums[-1])
            bo = int(re.sub(r'\D', '', nums[1]) or 0) if len(nums) == 3 and '(' in nums[1] else 0
        except (ValueError, IndexError):
            pass
        after = rest[fi + 4:]
        pi = next((i for i, l in enumerate(after) if re.fullmatch(r'points', l, re.I)), None)
        if pi is not None:
            after = after[pi + 1:]
        while after and re.fullmatch(r'\d{1,3}', after[0]):
            after = after[1:]
        return ' '.join(rest[:fi]).strip() or 'TBD', ' '.join(after).strip() or 'TBD', s1, s2, 'in' if live or s1 is not None else 'pre', bo
    for i in range(len(rest) - 1):
        if re.fullmatch(r'\d{1,2}', rest[i]) and re.fullmatch(r'\d{1,2}', rest[i + 1]):
            s1, s2 = int(rest[i]), int(rest[i + 1]); left, right = rest[:i], rest[i + 2:]; break
    else:
        cut = next((i for i, l in enumerate(rest) if re.fullmatch(r'\d{1,2}:\d{2}', l)), None)
        if cut is None:
            cut = len(rest) // 2
            left, right = rest[:cut], rest[cut:]
        else:
            left, right = rest[:cut], rest[cut + 1:]
    p1, p2 = ' '.join(left).strip(), ' '.join(right).strip()
    done = re.search(r'complete|result|finish', c.get('status', ''), re.I)
    st = 'in' if live else ('post' if done or (s1 is not None and s1 != s2 and not re.search(r'upcoming', c.get('status', ''), re.I)) else 'pre')
    if st == 'post' and s1 is None:
        st = 'pre'
    return p1 or 'TBD', p2 or 'TBD', s1, s2, st, 0

def nice(s):
    # WST writes headings and names in capitals
    if not s.isupper():
        return s
    t = re.sub(r"\b(Mc|Mac)([a-z])", lambda m: m.group(1) + m.group(2).upper(), s.title())
    return t.replace('Betvictor', 'BetVictor').replace("'S ", "'s ")

def pid(name):
    return re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-') or 'tbd'

def main():
    now = dt.datetime.now(dt.timezone.utc)
    lo, hi = now - dt.timedelta(days=BACK), now + dt.timedelta(days=AHEAD)
    try:
        old = json.load(open(OUT, encoding='utf-8'))
    except Exception:
        old = {}
    events, players, matches = dict(old.get('events') or {}), dict(old.get('players') or {}), {}
    for m in old.get('matches') or []:
        t = dt.datetime.fromisoformat(m['t'].replace('Z', '+00:00'))
        if lo <= t <= hi:
            matches[str(m['id'])] = m

    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(timezone_id='UTC', locale='en-GB', viewport={'width': 1280, 'height': 2000},
                            user_agent='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36')
        pg = ctx.new_page()
        pg.goto(SITE + '/', wait_until='domcontentloaded', timeout=60000)
        pg.wait_for_selector('a[href*="/matches/"]', timeout=45000)
        seen = {}
        for e in pg.evaluate(EVENTS_JS):
            eid = e['href'].split('/matches/')[-1].split('?')[0]
            if not re.fullmatch(r'[0-9a-f-]{36}', eid) or eid in seen:
                continue
            text = ' '.join(e['lines'])
            rng = parse_range(text)
            name = next((l for l in e['lines'] if not re.search(r'^(view|buy)\b', l, re.I) and not parse_range(l)), 'Snooker')
            where = next((l for l in e['lines'] if ',' in l and not re.search(r'\d', l)), '')
            seen[eid] = (name, where, rng)
        print(len(seen), 'events with match lists:', '; '.join(f'{v[0]} {v[2]}' for v in seen.values()))

        for eid, (name, where, rng) in seen.items():
            if rng and (rng[0] > hi.date() or rng[1] < lo.date()):
                continue
            start = rng[0] if rng else now.date()
            try:
                pg.goto(f'{SITE}/matches/{eid}', wait_until='domcontentloaded', timeout=60000)
                pg.wait_for_selector('a[href*="/match-centre/"]', timeout=45000)
                pg.wait_for_timeout(2500)
                for _ in range(6):   # bring any lazily loaded rounds in
                    pg.mouse.wheel(0, 6000); pg.wait_for_timeout(400)
                cards = pg.evaluate(MATCHES_JS)
            except Exception as ex:
                print('event', name, ex); continue
            events[eid] = {'n': nice(name), 'v': '', 'c': where}
            kept = 0
            for c in cards:
                t = match_time(c['lines'], start)
                if not t or not (lo <= t <= hi):
                    continue
                p1, p2, s1, s2, st, bo = parse_card(c)
                p1, p2 = nice(p1), nice(p2)
                i1, i2 = pid(p1), pid(p2)
                players[i1] = {'n': p1, 's': p1}; players[i2] = {'n': p2, 's': p2}
                w = (i1 if s1 > s2 else i2) if st == 'post' and s1 is not None and s1 != s2 else 0
                matches[c['id']] = {'id': c['id'], 'e': eid, 'r': nice(c.get('round', '')), 'bo': bo, 'p1': i1, 'p2': i2,
                                    's1': s1 if s1 is not None else '', 's2': s2 if s2 is not None else '', 'w': w,
                                    't': t.strftime('%Y-%m-%dT%H:%M:%SZ'), 'est': False, 'st': st, 'brk': False}
                kept += 1
            print(f'{name}: {len(cards)} cards, {kept} in range')
        b.close()

    if not matches and not old.get('matches'):
        raise SystemExit('No matches read from wst.tv; the page layout may have changed.')
    bos = {(m['e'], m['r']): m['bo'] for m in matches.values() if m['bo']}   # same length for a whole round
    for m in matches.values():
        m['bo'] = m['bo'] or bos.get((m['e'], m['r']), 0)
    used = {m['e'] for m in matches.values()}
    who = {m[k] for m in matches.values() for k in ('p1', 'p2')}
    players = {k: v for k, v in players.items() if k in who}
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump({'updated': now.isoformat(timespec='minutes'), 'source': 'wst.tv',
                   'events': {k: v for k, v in events.items() if k in used},
                   'players': players,
                   'matches': sorted(matches.values(), key=lambda m: (m['t'], str(m['id'])))},
                  f, ensure_ascii=False, separators=(',', ':'))
    print(f'{len(matches)} matches -> {OUT}')

if __name__ == '__main__':
    main()
