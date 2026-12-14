# Fixtures

Single-page app: fixtures, results and where to watch, for four sports. The bar at the bottom switches sport (keys 1–4 on a keyboard); the app remembers the last one.

- **Football**: competitions including internationals.
- **Tennis**: ATP and WTA tours, grouped by tournament and draw, with set scores.
- **NBA**: NBA (WNBA can be ticked in Leagues).
- **Snooker**: World Snooker Tour events, grouped by tournament, with frame scores.

Everything below works the same in every sport: day and week views, highlight/ignore (teams or players), TV channel per match, rights holders, highlights.

- **Day view**: ‹ › move a day, « » move a week, tap the date for today (tap again for a date picker). Swipe left/right also changes day.
- **Week view**: Monday–Sunday calendar. Tap a day header to open that day.
- **Leagues / Tours / Players**: tick or untick competitions per sport. Football defaults are Premier League, LaLiga, Bundesliga, Champions League and Nations League; tennis ATP and WTA; NBA; snooker.
- **Teams / players**: in that sheet (with search; tennis players listed in ranking order), or in any match: ★ highlight (shown on top, never hidden) or Ignore (hidden unless the opponent is highlighted).
- **Match detail**: score, venue, and TV channels per country.

## Data
- Football, NBA and tennis fixtures and results: ESPN's public JSON API (no key), refreshed every minute while today is on screen. Tennis days come back as whole tournaments, so the app asks for one day (day view) or three (week view) per tour.
- Snooker: the **Snooker** GitHub Action (`.github/workflows/snooker.yml`, every 30 minutes) opens World Snooker Tour's public site (wst.tv) in a headless browser, reads the live and upcoming events and each event's match list, and writes `snooker.json`. No account or key. Results stay for 4 days after an event ends. If WST redesign their pages the job fails visibly in Actions and the last good file stays.
- Where to watch: `rights.json` lists each competition's rights holders per country for the season (from the official league/UEFA pages, source linked in the app). Israel is listed for 26 competitions (source per entry, `israel_source` where it differs from the main one). Edit it in the GitHub app when deals change or to add a competition (keys are ESPN league ids such as `eng.1`, plus `nba`, `atp`, `wta` and `snooker`).
- Exact channel per match: the **TV listings** GitHub Action (`.github/workflows/tv.yml`) runs every 6 hours. It uses the open-source iptv-org EPG grabber to download TV guides for the channels in `epg/channels.xml` (Belgium, Netherlands, France, UK, Spain, Israel, Sky Germany/Italy, beIN international; Hebrew NBA team names are recognised in Israeli listings), then `epg/extract.py` writes `tv.json` (match-style listings, plus any tennis, snooker or basketball listing). For tennis and snooker a listing is matched by player surname, or else by the tournament's live session at that time, shown with its programme title as a likely match. Run it any time from Actions → TV listings → Run workflow (also in the GitHub app). The app matches fixtures by kickoff time and team names; your first pinned country's channel shows under each fixture.
- Optional: exact channel per match from TheSportsDB (`eventstv.php`) with a Premium key ($9/month), pasted in ⚙ Settings and stored only in your browser.

- Highlights: the **Highlights** job also checks @NBA, @TennisTV, @WTA, @WorldSnookerTour and @eurosport on YouTube (Belgian availability checked as for football).

## Hosting
Served by GitHub Pages from `main` (root). No build step: edit `index.html` and commit.
