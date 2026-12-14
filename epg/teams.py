#!/usr/bin/env python3
"""Download team lists for every competition in the app into teams.json.
ESPN's /teams endpoint can't be read from a web page (no CORS), so the app reads this file instead.
Football competitions are read from index.html; NBA/WNBA teams and ATP/WTA ranking lists are added below."""
import json, re, urllib.request

ids = re.findall(r"\['[^']+','([a-z0-9._]+)','", open('index.html', encoding='utf-8').read())
out = {}
for lg in ids:
    try:
        with urllib.request.urlopen(f'https://site.api.espn.com/apis/site/v2/sports/soccer/{lg}/teams', timeout=30) as r:
            j = json.load(r)
        teams = (j.get('sports') or [{}])[0].get('leagues', [{}])[0].get('teams', [])
        out[lg] = sorted(({'id': t['team'].get('id', ''), 'name': t['team'].get('displayName', ''),
                           'short': t['team'].get('shortDisplayName', ''),
                           'logo': (t['team'].get('logos') or [{}])[0].get('href', '')} for t in teams),
                         key=lambda t: t['name'])
    except Exception as e:
        print(lg, 'failed:', e)
def espn(url):
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r)
for lg in ('nba', 'wnba'):
    try:
        teams = (espn(f'https://site.api.espn.com/apis/site/v2/sports/basketball/{lg}/teams').get('sports') or [{}])[0].get('leagues', [{}])[0].get('teams', [])
        out[lg] = sorted(({'id': t['team'].get('id', ''), 'name': t['team'].get('displayName', ''),
                           'short': t['team'].get('shortDisplayName', ''),
                           'logo': (t['team'].get('logos') or [{}])[0].get('href', '')} for t in teams), key=lambda t: t['name'])
    except Exception as e:
        print(lg, 'failed:', e)
for lg in ('atp', 'wta'):  # players in ranking order (ids match the scoreboard's competitor ids)
    try:
        ranks = (espn(f'https://site.api.espn.com/apis/site/v2/sports/tennis/{lg}/rankings').get('rankings') or [{}])[0].get('ranks', [])
        out[lg] = [{'id': r['athlete'].get('id', ''), 'name': r['athlete'].get('displayName', ''),
                    'short': r['athlete'].get('shortname') or r['athlete'].get('lastName', ''),
                    'logo': r['athlete'].get('flag', '')} for r in ranks if r.get('athlete')][:300]
    except Exception as e:
        print(lg, 'failed:', e)
with open('teams.json', 'w', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
print(f'{sum(len(v) for v in out.values())} teams in {len(out)} competitions')
