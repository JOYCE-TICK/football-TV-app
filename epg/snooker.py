#!/usr/bin/env python3
"""Write snooker.json for the app's Snooker tab from the snooker.org API (https://api.snooker.org).

snooker.org needs an approved name sent in the X-Requested-By header: email webmaster@snooker.org
to request one, then save it as the repository secret SNOOKER_API_NAME. Free for non-commercial use;
the app credits snooker.org. Calls are spaced out to stay polite (a run is about a dozen requests).

Output: {"updated", "events": {id: {n, v, c}}, "players": {id: {n, s}},
         "matches": [{id, e, r, bo, p1, p2, s1, s2, w, t, est, st, brk}]}
"""
import json, os, sys, time, datetime as dt, urllib.request, urllib.parse

NAME = os.environ.get('SNOOKER_API_NAME', '').strip()
OUT = 'snooker.json'
BASE = 'https://api.snooker.org/'
PAUSE = 6          # seconds between requests
BACK, AHEAD = 3, 8 # days of matches kept around today

calls = 0
def api(**q):
    global calls
    if calls:
        time.sleep(PAUSE)
    calls += 1
    req = urllib.request.Request(BASE + '?' + urllib.parse.urlencode(q), headers={'X-Requested-By': NAME, 'User-Agent': 'fixtures-app'})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.load(r)

def when(s):
    if not s:
        return None
    try:
        t = dt.datetime.fromisoformat(str(s).replace('Z', '+00:00'))
        return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)
    except Exception:
        return None

def pname(p):
    first = ' '.join(x for x in (p.get('FirstName'), p.get('MiddleName')) if x).strip()
    last = (p.get('LastName') or '').strip()
    full = f'{last} {first}' if p.get('SurnameFirst') else f'{first} {last}'
    return {'n': full.strip() or p.get('ShortName') or '?', 's': last or full.strip()}

def write(obj):
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))

def main():
    now = dt.datetime.now(dt.timezone.utc)
    if not NAME:
        print('No SNOOKER_API_NAME secret; writing setup note.')
        write({'updated': now.isoformat(timespec='minutes'), 'matches': [],
               'setup': 'Snooker needs a free snooker.org API name: email webmaster@snooker.org, '
                        'then add it as the repository secret SNOOKER_API_NAME and run Actions > Snooker.'})
        return
    lo, hi = now - dt.timedelta(days=BACK), now + dt.timedelta(days=AHEAD)

    season = (api(t=20) or [{}])[0].get('CurrentSeason') or now.year - (1 if now.month < 6 else 0)
    events = []
    for s in {season, season - 1} if now.month < 6 else {season}:
        try:
            events += api(t=5, s=s, tr='main') or []
        except Exception as e:
            print('events', s, e)
    def overlaps(ev):
        a, b = when(ev.get('StartDate')), when(ev.get('EndDate'))
        return a and b and a <= hi and b + dt.timedelta(days=1) >= lo
    live = {ev['ID']: ev for ev in events if overlaps(ev)}
    print(len(live), 'events around today:', ', '.join(ev.get('Name', '?') for ev in live.values()))

    out_ev, out_m, used = {}, [], set()
    for eid, ev in live.items():
        out_ev[str(eid)] = {'n': ev.get('Name', ''), 'v': ev.get('Venue', ''), 'c': ', '.join(x for x in (ev.get('City'), ev.get('Country')) if x)}
        try:
            rounds = {r['Round']: r for r in api(t=12, e=eid) or []}
        except Exception as e:
            print('rounds', eid, e); rounds = {}
        try:
            ms = api(t=6, e=eid) or []
        except Exception as e:
            print('matches', eid, e); continue
        for m in ms:
            t = when(m.get('ScheduledDate')) or when(m.get('StartDate'))
            if not t or t < lo or t > hi:
                continue
            p1, p2 = m.get('Player1ID') or 0, m.get('Player2ID') or 0
            if not p1 and not p2:
                continue
            w = m.get('WinnerID') or 0
            started = when(m.get('StartDate'))
            st = 'post' if w or when(m.get('EndDate')) else ('in' if started and started <= now else 'pre')
            rd = rounds.get(m.get('Round'), {})
            dist = rd.get('Distance') or 0
            out_m.append({'id': m['ID'], 'e': str(eid), 'r': rd.get('RoundName', ''), 'bo': dist * 2 - 1 if dist else 0,
                          'p1': p1, 'p2': p2, 's1': m.get('Score1', 0), 's2': m.get('Score2', 0), 'w': w,
                          't': t.strftime('%Y-%m-%dT%H:%M:%SZ'), 'est': bool(m.get('Estimated')),
                          'st': st, 'brk': bool(m.get('OnBreak'))})
            used |= {p1, p2}

    players = {}
    try:
        for p in api(t=10, st='p', s=season) or []:
            players[p['ID']] = pname(p)
    except Exception as e:
        print('players', e)
    missing = [p for p in used if p and p not in players]
    for i in range(0, min(len(missing), 60), 20):   # amateurs and invitees, in small batches
        try:
            for p in api(t=9, p=','.join(map(str, missing[i:i + 20]))) or []:
                players[p['ID']] = pname(p)
        except Exception as e:
            print('player batch', e)

    write({'updated': now.isoformat(timespec='minutes'), 'source': 'snooker.org',
           'events': out_ev, 'players': {str(k): v for k, v in players.items()},
           'matches': sorted(out_m, key=lambda m: (m['t'], m['id']))})
    print(f'{len(out_m)} matches in {len(out_ev)} events, {len(players)} players, {calls} requests -> {OUT}')

if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print('snooker.org failed:', e)
        sys.exit(0 if os.path.exists(OUT) else 1)  # keep the last good file
