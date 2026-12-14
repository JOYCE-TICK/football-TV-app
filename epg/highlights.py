#!/usr/bin/env python3
"""Find official YouTube highlights for finished matches, keeping only videos viewable in Belgium.

Cheap on quota: reads the latest uploads of official channels (playlistItems: 1 unit per call),
matches titles to ESPN results, then checks Belgian availability with videos.list (1 unit per 50).
A few search.list calls (100 units each, regionCode=BE) are used as a fallback for big matches.
Writes highlights.json: {"<league>:<espn id>": {"url","title","channel"}}.
"""
import json, os, re, sys, time, unicodedata, urllib.parse, urllib.request, datetime as dt

KEY = os.environ.get('YOUTUBE_API_KEY', '').strip()
OUT = 'highlights.json'
REGION = 'BE'
DAYS_BACK = 4
SEARCH_CAP = 5          # fallback searches per run (500 units); job runs every 2 h

# Official channels by handle. Unknown handles are skipped and listed in the output for review.
CHANNELS = {
    'eng.1': ['@premierleague', '@SkySportsPremierLeague', '@playsportsbe'],
    'esp.1': ['@LaLiga', '@DAZNFootball'],
    'ger.1': ['@bundesliga'],
    'fra.1': ['@Ligue1', '@Ligue1UberEats'],
    'ita.1': ['@seriea'],
    'bel.1': ['@ProLeague', '@playsportsbe', '@DAZNBelgie'],
    'ned.1': ['@ESPNNL', '@Eredivisie'],
    'uefa.champions': ['@UEFA', '@ChampionsLeague', '@VTMGO', '@playsportsbe'],
    'uefa.europa': ['@UEFA', '@UEFAEuropaLeague', '@playsportsbe'],
    'uefa.europa.conf': ['@UEFA', '@playsportsbe'],
    'uefa.nations': ['@UEFA', '@VTMGO', '@belgianreddevils'],
    'uefa.euroq': ['@UEFA', '@belgianreddevils'],
    'fifa.worldq.uefa': ['@UEFA', '@belgianreddevils'],
    'fifa.friendly': ['@belgianreddevils'],
    'nba': ['@NBA'],
    'atp': ['@TennisTV'],
    'wta': ['@WTA'],
    'snooker': ['@WorldSnookerTour', '@eurosport'],
}
PATH = {'nba': 'basketball', 'wnba': 'basketball', 'atp': 'tennis', 'wta': 'tennis'}  # ESPN sport per league; default soccer
OFFICIAL_WORDS = re.compile(r'premier league|sky sports|play sports|laliga|dazn|bundesliga|ligue 1|serie a|pro league|uefa|champions league|vtm|eredivisie|espn|red devils|rode duivels|diables rouges|\bnba\b|tennis tv|\bwta\b|snooker|eurosport', re.I)
GENERIC = set('fc cf afc sc ac as fk sk kv krc rsc rc cd ud ssc sv vfl vfb tsg the and de la le el del di du der of united city real sporting club athletic atletico town county'.split())
ALIAS = {'munchen': 'munich', 'spurs': 'tottenham', 'man': 'manchester', 'utd': 'united', 'wolves': 'wolverhampton',
         'nottm': 'nottingham', 'psg': 'paris', 'inter': 'internazionale', 'milano': 'milan', 'koln': 'cologne'}

def api(path, **q):
    q['key'] = KEY
    url = f'https://www.googleapis.com/youtube/v3/{path}?' + urllib.parse.urlencode(q)
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r)

ERRORS = []

def rfc3339(s):
    # ESPN gives "2026-11-29T16:30Z"; YouTube wants seconds: "2026-11-29T16:30:00Z"
    try:
        t = dt.datetime.fromisoformat((s or '').replace('Z', '+00:00'))
    except Exception:
        t = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)
    return t.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')

def espn(lg, day):
    url = f'https://site.api.espn.com/apis/site/v2/sports/{PATH.get(lg, "soccer")}/{lg}/scoreboard?dates={day}'
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.load(r).get('events', [])

def side(c):
    # a team, a tennis player or a doubles pair, as {displayName, shortDisplayName}
    if c.get('team'):
        return c['team']
    a, ro = c.get('athlete') or {}, c.get('roster') or {}
    name = a.get('displayName') or ro.get('displayName') or ' / '.join(x.get('displayName', '') for x in ro.get('athletes') or [])
    return {'displayName': name, 'shortDisplayName': (name.split() or [''])[-1]}

def finished(lg, day):
    # [(key, start, home, away)] of finished matches; tennis days hold whole tournaments
    out = []
    for e in espn(lg, day):
        comps = [c for g in e.get('groupings') or [] for c in g.get('competitions') or []] if PATH.get(lg) == 'tennis' else [None]
        for c in comps:
            st = ((c or e).get('status') or {}).get('type') or {}
            if st.get('state') != 'post':
                continue
            c0 = c or (e.get('competitions') or [{}])[0]
            cs = c0.get('competitors') or []
            h = next((x for x in cs if x.get('homeAway') == 'home'), cs[0] if cs else {})
            a = next((x for x in cs if x.get('homeAway') == 'away'), cs[1] if len(cs) > 1 else {})
            out.append((f"{lg}:{(c or e)['id']}", (c or e).get('date'), side(h), side(a)))
    return out

def snooker_finished():
    try:
        j = json.load(open('snooker.json', encoding='utf-8'))
    except Exception:
        return []
    P = j.get('players') or {}
    nm = lambda i: {'displayName': (P.get(str(i)) or {}).get('n', ''), 'shortDisplayName': (P.get(str(i)) or {}).get('s', '')}
    return [(f"snooker:{m['id']}", m.get('t'), nm(m['p1']), nm(m['p2'])) for m in j.get('matches') or [] if m.get('st') == 'post']

def words(s):
    s = unicodedata.normalize('NFD', str(s or '')).encode('ascii', 'ignore').decode().lower().replace("'", '')
    return [ALIAS.get(w, w) for w in re.split(r'[^a-z0-9]+', s) if w]

def keys(team):
    ks = set()
    for n in (team.get('displayName'), team.get('shortDisplayName'), team.get('name')):
        ks |= {w for w in words(n) if w not in GENERIC and len(w) > 2}
    return ks

def mentions(title, ks):
    t = set(words(title))
    return bool(ks & t)

def main():
    if not KEY:
        print('No YOUTUBE_API_KEY secret; skipping highlights.'); return
    try:
        state = json.load(open(OUT))
    except Exception:
        state = {}
    found = state.get('found', {})
    tried = state.get('tried', {})
    now = dt.datetime.now(dt.timezone.utc)

    # 1. finished matches of the last few days
    matches = []
    for lg in CHANNELS:
        if lg == 'snooker':
            rows = snooker_finished()
        else:
            rows = []
            for d in range(DAYS_BACK + 1):
                day = (now - dt.timedelta(days=d)).strftime('%Y%m%d')
                try:
                    rows += finished(lg, day)
                except Exception as e:
                    print('espn', lg, day, e)
        cutoff = (now - dt.timedelta(days=DAYS_BACK + 1)).strftime('%Y-%m-%d')
        for key, start, h, a in rows:
            if key in found or (start or '') < cutoff:
                continue
            matches.append({'key': key, 'lg': lg, 'start': start, 'home': h, 'away': a})
    matches = list({m['key']: m for m in matches}.values())
    print(len(matches), 'finished matches without highlights')

    # 2. latest uploads of official channels
    resolved, uploads = {}, {}
    for handle in sorted({h for hs in CHANNELS.values() for h in hs}):
        try:
            j = api('channels', part='contentDetails,snippet', forHandle=handle)
            it = (j.get('items') or [None])[0]
            if not it:
                resolved[handle] = None; continue
            pl = it['contentDetails']['relatedPlaylists']['uploads']
            resolved[handle] = it['snippet']['title']
            vids = []
            tok = None
            for _ in range(2):  # newest 100 uploads
                q = dict(part='snippet', playlistId=pl, maxResults=50)
                if tok: q['pageToken'] = tok
                r = api('playlistItems', **q)
                vids += [{'id': x['snippet']['resourceId']['videoId'], 'title': x['snippet']['title'],
                          'published': x['snippet']['publishedAt'], 'channel': it['snippet']['title']}
                         for x in r.get('items', []) if x['snippet'].get('resourceId', {}).get('videoId')]
                tok = r.get('nextPageToken')
                if not tok: break
            uploads[handle] = vids
        except Exception as e:
            print('channel', handle, e); resolved[handle] = None

    def candidates(m, pool):
        hk, ak = keys(m['home']), keys(m['away'])
        out = []
        for v in pool:
            if v['published'] < (m['start'] or '') : continue
            t = v['title']
            if not (mentions(t, hk) and mentions(t, ak)): continue
            if re.search(r'highlight|samenvatting|résumé|resume|resumen|zusammenfassung|sintesi|hoogtepunten|all goals|goals|extended|best shots', t, re.I) is None:
                continue
            out.append(v)
        return out

    picks = {}
    for m in matches:
        pool = [v for h in CHANNELS[m['lg']] for v in uploads.get(h, [])]
        picks[m['key']] = candidates(m, pool)

    ok = set()
    def check(ids):
        ids = sorted(set(ids) - ok)
        for i in range(0, len(ids), 50):
            try:
                r = api('videos', part='contentDetails,status', id=','.join(ids[i:i + 50]))
            except Exception as e:
                print('videos', e); continue
            for v in r.get('items', []):
                rr = v.get('contentDetails', {}).get('regionRestriction', {})
                if 'allowed' in rr and REGION not in rr['allowed']: continue
                if REGION in rr.get('blocked', []): continue
                if v.get('status', {}).get('privacyStatus') != 'public': continue
                ok.add(v['id'])
    check(v['id'] for vs in picks.values() for v in vs)

    # 3. fallback search limited to videos viewable in Belgium, for matches whose channel videos are missing or blocked
    searches = 0
    for m in sorted(matches, key=lambda m: m['start'] or '', reverse=True):
        if any(v['id'] in ok for v in picks.get(m['key'], [])) or searches >= SEARCH_CAP: continue
        t = tried.get(m['key'], 0)
        if t >= 2: continue
        q = f"{m['home'].get('shortDisplayName') or m['home'].get('displayName')} {m['away'].get('shortDisplayName') or m['away'].get('displayName')}"
        try:
            r = api('search', part='snippet', q=q, type='video', regionCode=REGION, maxResults=15,
                    publishedAfter=rfc3339(m['start']), order='relevance')
            searches += 1
            tried[m['key']] = t + 1
            pool = [{'id': x['id']['videoId'], 'title': x['snippet']['title'], 'published': x['snippet']['publishedAt'],
                     'channel': x['snippet']['channelTitle']} for x in r.get('items', [])
                    if OFFICIAL_WORDS.search(x['snippet']['channelTitle'] or '')]
            picks[m['key']] = picks.get(m['key'], []) + candidates(m, pool)
        except Exception as e:
            body = getattr(e, 'read', lambda: b'')().decode('utf-8', 'ignore')[:300]
            print('search', q, e, body); ERRORS.append(f'search {q}: {e} {body}'); break
    check(v['id'] for vs in picks.values() for v in vs)

    blocked = {}
    for k, vs in picks.items():
        if vs and not any(v['id'] in ok for v in vs):
            blocked[k] = [f"{v['channel']}: {v['title'][:60]}" for v in vs[:3]]
    for k, vs in picks.items():
        good = [v for v in vs if v['id'] in ok]
        if good:
            v = sorted(good, key=lambda v: v['published'])[0]
            found[k] = {'url': f"https://www.youtube.com/watch?v={v['id']}", 'title': v['title'], 'channel': v['channel']}

    state = {'updated': now.isoformat(timespec='minutes'), 'channels': resolved, 'found': found,
             'tried': {k: v for k, v in tried.items() if k not in found},
             'blocked_in_BE': blocked, 'errors': ERRORS,
             'unmatched_sample': {h: [v['title'][:70] for v in vs[:8]] for h, vs in uploads.items() if h in ('@premierleague', '@SkySportsPremierLeague', '@playsportsbe')}}
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(state, f, ensure_ascii=False, indent=0)
    print(f"{len(found)} matches with highlights; {searches} searches; channels: " +
          ', '.join(f"{h}={'ok' if t else 'missing'}" for h, t in resolved.items()))

if __name__ == '__main__':
    main()
