#!/usr/bin/env python3
"""Download team lists for every competition in the app into teams.json.
ESPN's /teams endpoint can't be read from a web page (no CORS), so the app reads this file instead."""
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
with open('teams.json', 'w', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
print(f'{sum(len(v) for v in out.values())} teams in {len(out)} competitions')
