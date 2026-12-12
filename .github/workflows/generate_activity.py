"""Generate profile activity SVGs from GitHub's GraphQL contribution calendar."""
import datetime as dt
import json
import math
import os
from pathlib import Path
from urllib.request import Request, urlopen
from xml.sax.saxutils import escape

BG, FG, MUTED, GRID, ACCENT = '#0D1117', '#C9D1D9', '#8B949E', '#30363D', '#FF4000'
QUERY = '''query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) { contributionsCollection(from: $from, to: $to) {
    contributionCalendar { weeks { contributionDays { date contributionCount } } }
  } }
}'''

def fetch_calendar(login, token, now):
    first = now.date() - dt.timedelta(days=364)
    start = dt.datetime.combine(first, dt.time.min, tzinfo=dt.timezone.utc)
    payload = {'query': QUERY, 'variables': {'login': login, 'from': start.isoformat(), 'to': now.isoformat()}}
    req = Request('https://api.github.com/graphql', data=json.dumps(payload).encode(), headers={
        'Authorization': f'Bearer {token}', 'Content-Type': 'application/json', 'User-Agent': 'profile-activity-generator'})
    with urlopen(req, timeout=30) as response:
        result = json.load(response)
    if result.get('errors'):
        raise RuntimeError('GitHub GraphQL: ' + '; '.join(e['message'] for e in result['errors']))
    weeks = result['data']['user']['contributionsCollection']['contributionCalendar']['weeks']
    by_day = {dt.date.fromisoformat(d['date']): int(d['contributionCount']) for w in weeks for d in w['contributionDays']}
    expected = [first + dt.timedelta(days=i) for i in range(365)]
    if any(d not in by_day for d in expected):
        raise RuntimeError('GitHub returned an incomplete contribution calendar; preserving prior SVGs.')
    return [(d, by_day[d]) for d in expected]

def text(x, y, value, size=12, color=FG, anchor='start', weight=400):
    return f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>'

def svg(width, height, title, body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}" font-family="Arial, Helvetica, sans-serif"><title>{escape(title)}</title><rect width="{width}" height="{height}" rx="12" fill="{BG}"/>{"".join(body)}</svg>\n'

def streaks(values):
    longest = run = 0
    for n in values:
        run = run + 1 if n else 0
        longest = max(longest, run)
    # A day still in progress does not end yesterday's streak.
    if values and not values[-1]:
        values = values[:-1]
    current = 0
    for n in reversed(values):
        if not n:
            break
        current += 1
    return current, longest

def graph(days):
    values = [n for _, n in days]
    W, H = 900, 265
    left, right, top, bottom = 58, 874, 67, 211
    step = max(1, math.ceil(max(values) / 4))
    ceiling = step * 4
    xs = [left + i * (right-left)/(len(days)-1) for i in range(len(days))]
    ys = [bottom - n*(bottom-top)/ceiling for n in values]
    p = [text(26, 30, 'Contribution activity / 31 days', 20, FG, weight=700),
         text(26, 48, f'{days[0][0].isoformat()} — {days[-1][0].isoformat()} · UTC', 11, MUTED),
         text(874, 31, f'{sum(values)} contributions', 14, ACCENT, 'end', 700)]
    for j in range(5):
        y = bottom - j*(bottom-top)/4
        p += [f'<path d="M{left} {y}H{right}" stroke="{GRID}" stroke-dasharray="3 5"/>', text(left-12, y+4, step*j, 11, MUTED, 'end')]
    pts = ' '.join(f'{x:.2f},{y:.2f}' for x, y in zip(xs, ys))
    p += [f'<polygon points="{left},{bottom} {pts} {right},{bottom}" fill="{ACCENT}" opacity=".13"/>',
          f'<polyline points="{pts}" fill="none" stroke="{ACCENT}" stroke-width="2.5" stroke-linejoin="round"/>']
    for x,y,(day,n) in zip(xs,ys,days):
        p.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3.1" fill="{ACCENT}"><title>{day}: {n}</title></circle>')
    for i in (0,5,10,15,20,25,30):
        p.append(text(round(xs[i],2), 237, days[i][0].strftime('%d %b'), 11, MUTED, 'middle'))
    return svg(W,H,'GitHub contribution activity over the last 31 days',p)

def summary(days):
    values = [n for _, n in days]
    current, longest = streaks(values)
    p = [text(26, 28, 'GitHub contributions / last 365 days', 17, FG, weight=700),
         text(874, 28, 'UTC · GitHub API', 11, MUTED, 'end')]
    for i,(name,n) in enumerate([('Total contributions',sum(values)),('Current streak',current),('Longest streak',longest)]):
        x = 150+300*i
        if i:
            p.append(f'<path d="M{i*300} 49V111" stroke="{GRID}"/>')
        p += [text(x, 80, n, 32, ACCENT, 'middle', 700), text(x, 104, name+(' (days)' if i else ''), 13, FG, 'middle')]
    return svg(900,128,'GitHub contributions and streaks over the last 365 days',p)

def main():
    now = dt.datetime.now(dt.timezone.utc)
    days = fetch_calendar(os.environ['PROFILE_USER'], os.environ['GITHUB_TOKEN'], now)
    out = Path('assets/activity')
    out.mkdir(parents=True, exist_ok=True)
    for filename, content in [('graph.svg',graph(days[-31:])),('summary.svg',summary(days))]:
        (out/filename).write_text(content, encoding='utf-8')

if __name__ == '__main__':
    main()
