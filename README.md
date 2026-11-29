# Football Fixtures

Single-page app: football fixtures and results by competition, including internationals.

- **Day view**: ‹ › move a day, « » move a week, tap the date for today (tap again for a date picker). Swipe left/right also changes day.
- **Week view**: Monday–Sunday calendar. Tap a day header to open that day.
- **Leagues**: tick or untick competitions. Defaults are Premier League, LaLiga, Bundesliga, Champions League and Nations League.
- **Teams**: in Leagues → Teams, or in any match: ★ highlight (shown on top, never hidden) or Ignore (hidden unless the opponent is highlighted).
- **Match detail**: score, venue, and TV channels per country.

## Data
- Fixtures and results: ESPN's public JSON API (no key), refreshed every minute while today is on screen.
- Where to watch: `rights.json` lists each competition's rights holders per country for the season (from the official league/UEFA pages, source linked in the app). Edit it in the GitHub app when deals change or to add a competition (keys are ESPN league ids such as `eng.1`).
- Optional: exact channel per match from TheSportsDB (`eventstv.php`) with a Premium key ($9/month), pasted in ⚙ Settings and stored only in your browser.

## Hosting
Served by GitHub Pages from `main` (root). No build step: edit `index.html` and commit.
