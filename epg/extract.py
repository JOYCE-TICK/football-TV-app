#!/usr/bin/env python3
"""Turn the grabbed XMLTV guide into a compact tv.json for the app.

Keeps programmes that look like a match broadcast: a title or subtitle with two
sides ("A - B", "A v B", "A vs B", "A x B", "A @ B"), or a 90-200 minute slot (listings titled
only with the competition carry the teams in the description). Also keeps tennis, snooker and
basketball listings of any length (tournament sessions run for hours; players are named in the
description). The app does the matching against fixtures.
"""
import json, re, sys, datetime as dt
import xml.etree.ElementTree as ET

COUNTRY = {
    'be': 'Belgium', 'nl': 'Netherlands', 'fr': 'France', 'uk': 'United Kingdom',
    'es': 'Spain', 'il': 'Israel', 'de': 'Germany / Austria (Sky)', 'it': 'Italy (Sky)',
    'int': 'beIN Sports (MENA)', 'us': 'beIN Sports (USA)',
}
SIDES = re.compile(r'\S\s+(-|–|—|v|vs\.?|x|@|contre|gegen|tegen)\s+\S', re.I)
SPORT = re.compile(r'tennis|tenis|טניס|\batp\b|\bwta\b|wimbledon|roland|davis cup|billie jean|snooker|סנוקר|\bnba\b|\bwnba\b|basket|כדורסל', re.I)

def ts(s):
    s = s.strip()
    t = dt.datetime.strptime(s[:14], '%Y%m%d%H%M%S')
    off = s[14:].strip()
    if off:
        sign = 1 if off[0] == '+' else -1
        t -= sign * dt.timedelta(hours=int(off[1:3]), minutes=int(off[3:5]))
    return t.replace(tzinfo=dt.timezone.utc)

def main(src, dst):
    now = dt.datetime.now(dt.timezone.utc)
    lo, hi = now - dt.timedelta(days=2), now + dt.timedelta(days=9)
    chans, progs = {}, []
    for _, el in ET.iterparse(src, events=('end',)):
        if el.tag == 'channel':
            cid = el.get('id', '')
            cc = cid.rsplit('.', 1)[-1]
            name = (el.findtext('display-name') or cid).strip()
            chans[cid] = [COUNTRY.get(cc, cc), name]
            el.clear()
        elif el.tag == 'programme':
            try:
                a, b = ts(el.get('start')), ts(el.get('stop') or el.get('start'))
            except Exception:
                el.clear(); continue
            if b < lo or a > hi:
                el.clear(); continue
            title = (el.findtext('title') or '').strip()
            sub = (el.findtext('sub-title') or '').strip()
            desc = (el.findtext('desc') or '').strip()
            mins = (b - a).total_seconds() / 60
            two_sides = SIDES.search(title) or SIDES.search(sub)
            # Listings titled only with the competition ("Premier League") carry the teams in the description.
            desc_sides = not two_sides and 90 <= mins <= 200
            other = not two_sides and mins <= 720 and SPORT.search(' '.join((title, sub, desc)))
            if two_sides or desc_sides or other:
                extra = ' '.join(x for x in (sub, desc[:240] if other else '') if x) if other else (sub if sub else ('' if two_sides else desc[:120]))
                progs.append([el.get('channel'), int(a.timestamp() // 60), int(b.timestamp() // 60), title, extra])
            el.clear()
    used = {p[0] for p in progs}
    out = {
        'updated': now.isoformat(timespec='minutes'),
        'channels': {k: v for k, v in chans.items() if k in used},
        'p': sorted(progs, key=lambda p: (p[1], p[0])),
    }
    with open(dst, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
    print(f'{len(progs)} programmes on {len(used)} channels -> {dst}')

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
