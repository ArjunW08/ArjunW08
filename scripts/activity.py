"""Draw the activity card on the profile README from live GitHub data.

Standard library only. The daily workflow runs:  python scripts/activity.py
To preview without the API:                      python scripts/activity.py --data sample.json
"""
import json
import os
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path

LOGIN = os.environ.get("PROFILE_LOGIN", "ArjunW08")
# Notebook output and generated Makefiles count as code size, so they would drown out the rest.
HIDE_LANGUAGES = {"Jupyter Notebook", "Makefile", "CMake"}
OUT = Path(__file__).resolve().parent.parent / "assets"
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
# One dark design for every visitor. It has its own navy panel, so it also works on GitHub's light theme.
COLORS = dict(
    panel="#10263A", ink="#F4F8FC", muted="#B7CADC", empty="#2C465E", total="#62D6C9", peak="#F5DB7A",
    facts=["#8DB8FF", "#62D6C9", "#F5DB7A", "#C9A8FF", "#8EE29B", "#8DB8FF"],
    ramp=["#8DB8FF", "#62D6C9", "#8EE29B"],
)


def ask(query, **variables):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}", "User-Agent": LOGIN},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        body = json.load(response)
    if body.get("errors"):
        raise SystemExit(f"GitHub API error: {body['errors']}")
    return body["data"]["user"]


def longest_streak(days):
    best = run = 0
    previous = None
    for day in sorted(d for d, n in days.items() if n):
        current = date.fromisoformat(day)
        run = run + 1 if previous and current - previous == timedelta(days=1) else 1
        best, previous = max(best, run), current
    return best


def fetch():
    calendar = "contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}"
    user = ask(
        "query($l:String!){user(login:$l){createdAt contributionsCollection{totalCommitContributions "
        + calendar
        + "} repositories(first:100,ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC)"
        "{nodes{languages(first:20){edges{size node{name color}}}}}}}",
        l=LOGIN,
    )
    since = int(user["createdAt"][:4])
    this_year = datetime.now(timezone.utc).year
    years = " ".join(
        f'y{y}:contributionsCollection(from:"{y}-01-01T00:00:00Z",to:"{y}-12-31T23:59:59Z"){{{calendar}}}'
        for y in range(since, this_year + 1)
    )
    history = ask("query($l:String!){user(login:$l){" + years + "}}", l=LOGIN)
    every_day = {
        d["date"]: d["contributionCount"]
        for y in history.values()
        for w in y["contributionCalendar"]["weeks"]
        for d in w["contributionDays"]
    }
    sizes = {}
    for repo in user["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name, color = edge["node"]["name"], edge["node"]["color"] or "#8B949E"
            sizes[name] = [sizes.get(name, [0])[0] + edge["size"], color]
    last_year = user["contributionsCollection"]
    return {
        "weeks": [[[d["date"], d["contributionCount"]] for d in w["contributionDays"]]
                  for w in last_year["contributionCalendar"]["weeks"]],
        "total": last_year["contributionCalendar"]["totalContributions"],
        "commits": last_year["totalCommitContributions"],
        "all_time": sum(every_day.values()),
        "longest": longest_streak(every_day),
        "since": since,
        "languages": sizes,
    }


def draw(data):
    c = COLORS
    parts = []

    def text(x, y, value, size, fill="ink", weight=400, anchor="start"):
        parts.append(f'<text x="{x:.1f}" y="{y}" font-size="{size}" font-weight="{weight}" '
                     f'fill="{c.get(fill, fill)}" text-anchor="{anchor}">{escape(str(value))}</text>')

    weeks = [sum(n for _, n in week) for week in data["weeks"]]
    active = sum(1 for week in data["weeks"] for _, n in week if n)
    best = max(weeks, default=0)
    top = max(best, 1)

    text(0, 58, f'{data["total"]:,}', 64, "total", 700)
    text(0, 88, "contributions in the last year", 19, "muted")
    facts = [("Commits", data["commits"]), ("Active days", active), ("Best week", best),
             ("All time", data["all_time"]), ("Longest streak", f'{data["longest"]} day{"" if data["longest"] == 1 else "s"}'), ("On GitHub since", data["since"])]
    for i, (label, value) in enumerate(facts):
        x, y = (i % 3) * 132, 138 + (i // 3) * 62
        text(x, y, f"{value:,}" if isinstance(value, int) and label != "On GitHub since" else value, 25,
             c["facts"][i], 700)
        text(x, y + 21, label, 16, "muted")

    left, right, base, tall = 430, 846, 196, 150
    step = (right - left) / len(weeks)
    for i, n in enumerate(weeks):
        h = max(3, tall * n / top)
        ramp = c["ramp"]
        level = ramp[min(int(len(ramp) * n / top), len(ramp) - 1)]
        fill = c["peak"] if n and n == best else level if n else c["empty"]
        parts.append(f'<rect x="{left + i * step:.1f}" y="{base - h:.1f}" width="{step - 2:.1f}" height="{h:.1f}" fill="{fill}"/>')
    peak = weeks.index(best)
    px = left + (peak + .5) * step
    text(px, base - tall - 10, f"{best} in one week", 16, "peak", 600,
         "end" if px > right - 70 else "start" if px < left + 70 else "middle")
    first, last = (date.fromisoformat(data["weeks"][i][0][0]) for i in (0, -1))
    text(left, base + 22, first.strftime("%b %Y"), 16, "muted")
    text(right, base + 22, last.strftime("%b %Y"), 16, "muted", anchor="end")

    langs = sorted(((s, n, col) for n, (s, col) in data["languages"].items() if n not in HIDE_LANGUAGES), reverse=True)
    whole = sum(s for s, _, _ in langs) or 1
    shown = langs[:5]
    rest = whole - sum(s for s, _, _ in shown)
    if rest > 0:
        shown.append((rest, "Other", "#8B949E"))
    text(0, 270, "Languages by code size, notebooks left out", 16, "muted")
    x = 0
    for size, _, color in shown:
        w = 846 * size / whole
        parts.append(f'<rect x="{x:.1f}" y="284" width="{max(w - 2, 1):.1f}" height="14" fill="{escape(color)}"/>')
        x += w
    labels = [f"{name} {100 * size / whole:.0f}%" for size, name, _ in shown]
    widths = [18 + 9 * len(label) for label in labels]  # dot plus a generous estimate per letter
    scale = min(1, (846 - 14 * (len(shown) - 1)) / sum(widths)) if shown else 1
    gap = min(40, (846 - scale * sum(widths)) / max(len(shown) - 1, 1))
    x = 0
    for label, width, (_, _, color) in zip(labels, widths, shown):
        parts.append(f'<circle cx="{x + 6:.1f}" cy="321" r="6" fill="{escape(color)}"/>')
        text(x + 18, 327, label, round(16 * scale, 1))
        x += scale * width + gap

    label = f'{data["total"]} contributions in the last year, {data["commits"]} commits, {active} active days'
    pad = 28
    width, height = 846 + 2 * pad, 336 + 2 * pad
    back = f'<rect width="{width}" height="{height}" rx="14" fill="{c["panel"]}"/>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
            f'role="img" aria-label="{label}" font-family="{FONT}">{back}<g transform="translate({pad} {pad})">'
            + "".join(parts) + "</g></svg>\n")


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[2]).read_text()) if sys.argv[1:2] == ["--data"] else fetch()
    OUT.mkdir(exist_ok=True)
    (OUT / "activity.svg").write_text(draw(data), encoding="utf-8")
