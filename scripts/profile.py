"""Builds the profile README: live projects and stats, plus a sudoku that visitors play through issues.

Run by .github/workflows/profile.yml. Needs GITHUB_TOKEN and GITHUB_REPOSITORY.
"""
import json
import os
import random
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from functools import lru_cache
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
USER = "seadmustafa"
REPO = os.environ.get("GITHUB_REPOSITORY", f"{USER}/{USER}")
BOARD = ROOT / "data/sudoku.json"
STATS = ROOT / "data/stats.json"
TRAFFIC = ROOT / "data/traffic.json"
VISITS = ROOT / "data/visits.json"
COUNT_VISITS = False
COUNTER = f"https://komarev.com/ghpvc/?username={USER}&label=Profile+views&color=ff6b35&style=for-the-badge"
FIRST_YEAR = 2016
USERS = "200M+ users"
ROLES = ("Forward Deployed Engineer", "Solution Architect")
CLUES = 36
TITLE = "Sudoku move"

TITLES = {"mobility-logistics-system": "Beko Travel", "FT_Platform": "French Tacos"}
PICKS = ["polyglot-bank", "dino-rush-ar", "Teamviewer", "JobFinder"]
EPISODES = [
    ("polyglot-bank", "A digital bank built as microservices in six languages"),
    ("cited-rag", "Ask your documents a question and see the page each answer came from"),
    ("mobility-logistics-system", "Booking and operations for a coach line between Albania, Italy and France"),
    ("FT_Platform", "One platform for seven restaurant branches in Tirana, from order to receipt"),
    ("dino-rush-ar", "A T-Rex that bursts out of your floor in augmented reality"),
    ("JobFinder", "Finds new developer jobs and sends them to your WhatsApp"),
]


# ---------- GitHub ----------
def api(path, body=None, method=None, token=None):
    request = urllib.request.Request(
        f"https://api.github.com/{path}",
        data=json.dumps(body).encode() if body is not None else None,
        method=method,
        headers={
            "Authorization": f"Bearer {token or os.environ['GITHUB_TOKEN']}",
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as problem:
        reason = json.loads(problem.read() or b"{}").get("message", "")
        needs = problem.headers.get("X-Accepted-GitHub-Permissions", "")
        raise OSError(f"{problem.code} for {path}: {reason}. Needs: {needs}") from problem


def fetch(url, **headers):
    request = urllib.request.Request(url, headers={"User-Agent": "profile-readme", **headers})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode()


def public_calendar(query=""):
    """Contributions per day as the profile page shows them, which can include private ones the API leaves out."""
    page = fetch(f"https://github.com/users/{USER}/contributions{query}", **{"X-Requested-With": "XMLHttpRequest"})
    dates = dict(re.findall(r'data-date="([\d-]+)" id="([^"]+)"', page))
    counts = {spot: 0 if text.startswith("No") else int(text.split()[0].replace(",", ""))
              for spot, text in re.findall(r'<tool-tip[^>]*? for="([^"]+)"[^>]*>\s*((?:No|[\d,]+) contributions?)', page)}
    days = sorted((day, counts[spot]) for day, spot in dates.items())
    if len(days) < 360:
        raise ValueError("The contribution calendar has changed shape")
    return days


def fetch_traffic():
    """Adds GitHub's daily clone and view counts to the history. GitHub itself keeps only 14 days."""
    token = os.environ.get("TRAFFIC_TOKEN")
    if not token:
        return
    saved = json.loads(TRAFFIC.read_text()) if TRAFFIC.exists() else {"days": {}}
    today, fresh, totals, clones_by_repo = date.today().isoformat(), {}, {}, {}
    repos = [r["name"] for r in api(f"users/{USER}/repos?per_page=100&type=owner") if not r["fork"]]
    for repo in repos:
        for kind in ("clones", "views"):
            answer = api(f"repos/{USER}/{repo}/traffic/{kind}", token=token)
            totals[kind] = totals.get(kind, 0) + answer["count"]
            totals[f"unique_{kind}"] = totals.get(f"unique_{kind}", 0) + answer["uniques"]
            if kind == "clones":
                clones_by_repo[repo] = answer["count"]
            for entry in answer[kind]:
                day = fresh.setdefault(entry["timestamp"][:10], {"clones": 0, "views": 0, "visitors": 0})
                day[kind] += entry["count"]
                if kind == "views":
                    day["visitors"] += entry["uniques"]
    fresh.pop(today, None)
    saved["days"] |= fresh
    saved |= {"last14": totals, "repositories": len(repos), "top": max(clones_by_repo, key=clones_by_repo.get)}
    TRAFFIC.write_text(json.dumps(saved, indent=1, sort_keys=True) + "\n")


def fetch_visits():
    """Turns the counter's running total into visits per day. Reading the counter adds one, so that one is left out."""
    if not COUNT_VISITS:
        return
    # The counter doesn't answer GitHub's build machines, so read it through the image link on the profile page.
    image = re.search(r'<img src="(https://camo\.githubusercontent\.com/[^"]+)"[^>]*komarev', fetch(f"https://github.com/{USER}"))
    if not image:
        raise ValueError("The visit counter isn't on the profile page yet")
    numbers = re.findall(r">([\d,]+)<", fetch(image[1]))
    if not numbers:
        raise ValueError("The visit counter sent no number")
    total = int(numbers[-1].replace(",", ""))
    saved = json.loads(VISITS.read_text()) if VISITS.exists() else {"days": {}}
    today = date.today().isoformat()
    if "total" in saved:
        saved["days"][today] = saved["days"].get(today, 0) + max(0, total - saved["total"] - 1)
    saved["total"] = total
    VISITS.write_text(json.dumps(saved, indent=1) + "\n")


def fetch_stats():
    today = date.today()
    # Early in the year the new bar would be almost empty, so the charts wait for it to fill up.
    last_year = today.year if today.month > 3 else today.year - 1
    years = "".join(
        f'y{y}:contributionsCollection(from:"{y}-01-01T00:00:00Z",to:"{y}-12-31T23:59:59Z")'
        "{contributionCalendar{totalContributions}}" for y in range(FIRST_YEAR, last_year + 1))
    query = f"""query($u:String!){{user(login:$u){{{years} contributionsCollection{{contributionCalendar{{
      totalContributions weeks{{contributionDays{{date contributionCount}}}}}}}}}}}}"""
    user = api("graphql", {"query": query, "variables": {"u": USER}})["data"]["user"]
    calendar = user["contributionsCollection"]["contributionCalendar"]
    days = [(d["date"], d["contributionCount"]) for w in calendar["weeks"] for d in w["contributionDays"]]
    repos = api(f"users/{USER}/repos?sort=pushed&per_page=100&type=owner")
    skip = {*PICKS, USER, f"{USER}.github.io"}
    recent = [r["name"] for r in repos if not r["fork"] and not r["archived"] and r["name"] not in skip]
    per_year = {str(y): user[f"y{y}"]["contributionCalendar"]["totalContributions"]
                for y in range(FIRST_YEAR, last_year + 1)}
    try:
        days = public_calendar()
        for y in per_year:
            per_year[y] = sum(n for _, n in public_calendar(f"?from={y}-01-01&to={y}-12-31"))
    except (OSError, ValueError, KeyError) as problem:
        print(f"::warning::Using the API's contribution counts instead: {problem}")
    return summary(days, today) | {
        "contributions": sum(n for _, n in days),
        "years": per_year,
        "repositories": api(f"users/{USER}")["public_repos"],
        "recent": recent[:4],
    }


def summary(days, today):
    """Streaks, active days and the last 12 months, from (date, count) pairs."""
    current, longest = streaks(days)
    months = {}
    for day, count in days:
        months[day[:7]] = months.get(day[:7], 0) + count
    if today.day < 8:
        months.pop(today.isoformat()[:7], None)
    return {
        "current": current,
        "longest": longest,
        "active": sum(1 for _, count in days if count),
        "months": dict(sorted(months.items())[-12:]),
    }


def streaks(days):
    """Current and longest run of active days. A quiet today doesn't end the current run."""
    longest = run = 0
    counts = [count for _, count in sorted(days)]
    for count in counts:
        run = run + 1 if count else 0
        longest = max(longest, run)
    if counts and not counts[-1]:
        counts.pop()
    current = 0
    while counts and counts.pop():
        current += 1
    return current, longest


# ---------- Sudoku ----------
PEERS = [
    [j for j in range(81) if j != i and (j // 9 == i // 9 or j % 9 == i % 9
                                        or (j // 27 == i // 27 and j % 9 // 3 == i % 9 // 3))]
    for i in range(81)
]


def solve(grid, limit, rng=None):
    """Counts solutions up to limit. With limit 1, leaves the solution in grid."""
    best = None
    for i in range(81):
        if not grid[i]:
            used = {grid[j] for j in PEERS[i]}
            options = [n for n in range(1, 10) if n not in used]
            if best is None or len(options) < len(best[1]):
                best = (i, options)
                if len(options) < 2:
                    break
    if best is None:
        return 1
    cell, options = best
    if rng:
        rng.shuffle(options)
    found = 0
    for n in options:
        grid[cell] = n
        found += solve(grid, limit - found, rng)
        if found >= limit:
            if limit > 1:
                grid[cell] = 0
            return found
    grid[cell] = 0
    return found


def new_game(number, rng=None):
    rng = rng or random.Random()
    solution = [0] * 81
    solve(solution, 1, rng)
    puzzle, left = solution[:], 81
    order = list(range(41))
    rng.shuffle(order)
    for i in order:
        if left <= CLUES:
            break
        pair = {i, 80 - i}
        for j in pair:
            puzzle[j] = 0
        if solve(puzzle[:], 2) == 1:
            left -= len(pair)
        else:
            for j in pair:
                puzzle[j] = solution[j]
    return {"game": number, "puzzle": puzzle, "moves": []}


def solution_of(game):
    grid = game["puzzle"][:]
    solve(grid, 1)
    return grid


def place(cell):
    return f"row {cell // 9 + 1}, column {cell % 9 + 1}"


def parse_move(body):
    """Reads an issue form body. Returns (cell, number) or None."""
    cell = re.search(r"### Square\s+R([1-9])C([1-9])\s*(?:\n|$)", body or "")
    number = re.search(r"### Your number\s+([1-9])\s*(?:\n|$)", body or "")
    if not (cell and number):
        return None
    return (int(cell[1]) - 1) * 9 + int(cell[2]) - 1, int(number[1])


def play(game, login, body):
    """Applies one move. Returns (game, reply)."""
    back = f"[Back to the board](https://github.com/{USER}#sudoku)"
    move = parse_move(body)
    if not move:
        return game, f"I couldn't read that move. Click an empty square on the board and choose a number. {back}"
    cell, number = move
    if game["puzzle"][cell] or any(m["cell"] == cell for m in game["moves"]):
        return game, f"The square at {place(cell)} is already filled. {back}"
    if solution_of(game)[cell] != number:
        return game, f"{number} doesn't fit at {place(cell)}, so the board stays as it was. {back}"
    game["moves"].append({"cell": cell, "number": number, "player": login})
    if game["puzzle"].count(0) == len(game["moves"]):
        done = game["game"]
        return (new_game(done + 1) | {"solved_by": login},
                f"That was the last square: you finished game {done}! A new puzzle is up. {back}")
    return game, f"You placed {number} at {place(cell)}. {back}"


def play_open_issues(game):
    """Plays every waiting move, oldest first, so a skipped workflow run loses nothing."""
    issues = api(f"repos/{REPO}/issues?state=open&sort=created&direction=asc&per_page=100")
    replies = []
    for issue in issues:
        if "pull_request" in issue or not issue["title"].startswith(TITLE):
            continue
        game, reply = play(game, issue["user"]["login"], issue["body"])
        replies.append({"issue": issue["number"], "reply": reply})
    return game, replies


def send_replies(path):
    """Runs after the push, so nobody is told about a move that wasn't saved."""
    for item in json.loads(Path(path).read_text()):
        number = item["issue"]
        api(f"repos/{REPO}/issues/{number}/comments", {"body": item["reply"]})
        api(f"repos/{REPO}/issues/{number}", {"state": "closed"}, "PATCH")


# ---------- Pictures ----------
def draw_hero(stats, today):
    from PIL import Image, ImageDraw, ImageFont

    def font(name, size):
        return ImageFont.truetype(str(ROOT / "assets/fonts" / name), size)

    sans, cream, ember = "Inter-SemiBold.ttf", "#fbf3ea", "#ff8a5c"
    picture = Image.open(ROOT / "assets/hero-base.webp").convert("RGBA")
    pen = ImageDraw.Draw(picture)
    pen.polygon([(96, 108), (96, 152), (130, 130)], fill="#ff6b35")
    pen.text((152, 144), f"Now streaming, season {today.year - FIRST_YEAR + 1}", ember, font(sans, 40), anchor="ls")
    for word, y in (("SEAD", 398), ("MUSTAFA", 648)):
        pen.text((88, y), word, cream, font("Anton-Regular.ttf", 250), anchor="ls")
    for role, y in ((ROLES[0], 768), (ROLES[1], 850)):
        big = font(sans, 56)
        pen.text((92, y), role, cream, big, anchor="ls")
        pen.rounded_rectangle((94, y + 13, 92 + pen.textlength(role, big), y + 19), 3, fill="#ff6b35")
    small = font(sans, 38)
    width = pen.textlength(USERS, small) + 44
    pen.rounded_rectangle((94, 896, 94 + width, 962), 12, fill="#ff6b35")
    pen.text((116, 943), USERS, "#1c0b03", small, anchor="ls")
    pen.text((94 + width + 28, 943), "Products used internationally", cream, small, anchor="ls")
    picture.save(ROOT / "assets/hero.webp", quality=90, method=6)


@lru_cache
def load_font(name):
    from fontTools.ttLib import TTFont

    return TTFont(ROOT / "assets/fonts" / name)


def glyphs(text, size, x, y, name):
    """Text as an SVG path, because a README picture can't load a web font."""
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen

    font = load_font(name)
    shapes, cmap, scale = font.getGlyphSet(), font.getBestCmap(), size / font["head"].unitsPerEm
    pen = SVGPathPen(shapes, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
    for char in text:
        glyph = shapes[cmap.get(ord(char), ".notdef")]
        glyph.draw(TransformPen(pen, (scale, 0, 0, -scale, x, y)))
        x += glyph.width * scale
    return pen.getCommands(), x


def draw_poster(repo, rank=None):
    """A real photo of the project's subject, darkened at the bottom so the title stays readable."""
    from PIL import Image, ImageDraw, ImageFont

    photo = ROOT / f"assets/photos/{repo}.webp"
    picture = Image.open(photo if photo.exists() else ROOT / "assets/photos/other.webp").convert("RGB")
    picture = picture.resize((1280, 720))
    shade = Image.linear_gradient("L").resize((1280, 720)).point(lambda v: max(0, v - 95) * 235 // 160)
    if rank:
        corner = Image.linear_gradient("L").rotate(180).resize((1280, 720)).point(lambda v: max(0, v - 150))
        shade.paste(corner, (0, 0), corner)
    picture.paste((18, 10, 7), (0, 0), shade)
    pen = ImageDraw.Draw(picture)
    title, size = TITLES.get(repo, re.sub(r"[-_]+", " ", repo)).upper(), 140

    def anton(points):
        return ImageFont.truetype(str(ROOT / "assets/fonts/Anton-Regular.ttf"), points)

    while pen.textlength(title, anton(size)) > 1160:
        size -= 4
    pen.text((60, 660), title, "#fbf3ea", anton(size), anchor="ls")
    if rank:
        pen.text((60, 236), str(rank), "#ff6b35", anton(210), anchor="ls")
    mask = Image.new("L", picture.size)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, 1279, 719), 28, fill=255)
    picture.putalpha(mask)
    path = f"assets/posters/{repo}{f'-{rank}' if rank else ''}.webp"
    (ROOT / "assets/posters").mkdir(exist_ok=True)
    picture.resize((960, 540), Image.LANCZOS).save(ROOT / path, quality=84, method=6)
    return path


def draw_chart(file, title, note, bars, label):
    """Column chart as SVG. The highest bar is the story, so it alone gets the bright color."""
    width, height, left, right, base, top = 640, 360, 24, 616, 312, 128
    peak = max(value for _, value in bars) or 1
    slot = (right - left) / len(bars)
    bar = min(24, slot * .6)
    sans = "Inter-SemiBold.ttf"

    def text(words, size, x, y, fill, middle=False):
        if middle:
            x -= glyphs(words, size, 0, 0, sans)[1] / 2
        return f'<path d="{glyphs(words, size, x, y, sans)[0]}" fill="{fill}"/>'

    size = 25
    while glyphs(title, size, 0, 0, sans)[1] > right - left:
        size -= 1
    parts = [text(title, size, left, 50, "#fbf3ea"), text(note, 17, left, 80, "#cdb8a8"),
             f'<path d="M{left} {base}h{right - left}v1H{left}z" fill="#5b4338"/>']
    for i, (name, value) in enumerate(bars):
        x, tall = left + slot * (i + .5), (base - top) * value / peak
        best = value == peak
        if value:
            tall = max(tall, 2)
            r = min(4, tall)
            parts.append(
                f'<path d="M{x - bar / 2:.1f} {base}V{base - tall + r:.1f}q0-{r} {r}-{r}h{bar - 2 * r:.1f}'
                f'q{r} 0 {r} {r}V{base}z" fill="{"#ff6b35" if best else "#8f5a44"}"/>')
        if best or name in label:
            parts.append(text(f"{value:,}", 19 if best else 16, x, base - tall - 9, "#fbf3ea", True))
        parts.append(text(name, 15, x, base + 24, "#fbf3ea" if best else "#cdb8a8", True))
    (ROOT / f"assets/{file}.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">'
        f'<rect width="{width}" height="{height}" rx="14" fill="#120a07"/>{"".join(parts)}</svg>')
    return title


def reach_section():
    """Clones, repository views and profile visits. Each part appears once it has data."""
    parts, pictures = [], []

    def daily(file, title, note, days):
        bars = [(str(int(day[8:])), n) for day, n in days]
        pictures.append(f'<img src="assets/{file}.svg" width="400" alt="{title}">')
        draw_chart(file, title, note, bars, set())

    def span(days):
        return " to ".join(f"{date.fromisoformat(d):%B} {int(d[8:])}" for d in (days[0][0], days[-1][0]))

    if TRAFFIC.exists():
        traffic = json.loads(TRAFFIC.read_text())
        last = traffic["last14"]
        days = [(d, v["clones"]) for d, v in sorted(traffic["days"].items())[-14:]]
        daily("clones", f"My repositories were cloned {last['clones']:,} times in 14 days",
              f"Clones per day, {span(days)}", days)
        people = [(d, v["visitors"]) for d, v in sorted(traffic["days"].items())[-14:]]
        daily("visitors", f"{last['unique_views']:,} unique visitors to my repositories in 14 days",
              f"Unique visitors per day, {span(people)}", people)
        parts.append(
            "| Last 14 days | Total | Unique per repository |\n| :-- | --: | --: |\n"
            f"| Repository clones | {last['clones']:,} | {last['unique_clones']:,} |\n"
            f"| Repository views | {last['views']:,} | {last['unique_views']:,} |\n\n"
            f"Most cloned: [**{traffic['top']}**](https://github.com/{USER}/{traffic['top']}). "
            f"Counted by GitHub across {traffic['repositories']} public repositories, automated clones included. "
            "Someone who opens two repositories counts once in each.")
    if COUNT_VISITS:
        visits = json.loads(VISITS.read_text()) if VISITS.exists() else {"days": {}}
        days = sorted(visits["days"].items())[-14:]
        if len(days) > 1:
            average = round(sum(n for _, n in days) / len(days))
            daily("visits", f"About {average:,} profile visits a day", f"Visits per day, {span(days)}", days)
        parts.append(f'<p align="center"><img src="{escape(COUNTER)}" alt="Profile views"></p>')
    if not parts:
        return ""
    charts = f'<p align="center">\n{chr(10).join(pictures)}\n</p>\n\n' if pictures else ""
    return "\n## Reach\n\n" + charts + "\n\n".join(parts) + "\n"


def draw_charts(stats):
    years, months = stats["years"], stats["months"]
    last = max(years)
    before = {y: n for y, n in years.items() if y != last}
    record = max(before, key=before.get)
    title = f"{years[last]:,} contributions in {last}"
    if years[last] >= 2 * before[record]:
        title += f", {years[last] / before[record]:.1f} times my previous best year"
    elif years[last] > before[record]:
        title += ", my best year yet"
    first = draw_chart("years", title, "Contributions per year", list(years.items()), {record, str(int(last) - 1)})
    top = max(months, key=months.get)
    names = {m: date.fromisoformat(m + "-01") for m in months}
    title = f"{names[top]:%B} was my busiest month, with {months[top]:,}"
    if months[top] > before[record] and top[:4] == last:
        title = f"{names[top]:%B} alone, with {months[top]:,}, beat every year before {last}"
    runner = sorted(months, key=months.get)[-2]
    second = draw_chart("months", title, "Contributions per month, last 12 months",
                        [(f"{names[m]:%b}", n) for m, n in months.items()], {f"{names[runner]:%b}"})
    return first, second


def draw_static():
    """Board squares, buttons and cast labels. Only needed again when their look changes."""
    for col in range(3):
        for row in range(3):
            for kind in ("empty", "clue", "move"):
                for n in range(1, 10) if kind != "empty" else [0]:
                    fill = "#2a150c" if kind == "move" else "#120a07"
                    ink = "#ff9a6b" if kind == "move" else "#fbf3ea"
                    text = ""
                    if n:
                        width = glyphs(str(n), 18, 0, 0, "Inter-SemiBold.ttf")[1]
                        text = f'<path d="{glyphs(str(n), 18, 16 - width / 2, 22.5, "Inter-SemiBold.ttf")[0]}" fill="{ink}"/>'
                    # Thick lines go on the first row and column of each box, thin ones on the rest.
                    lines = "".join(
                        f'<path d="{d}" fill="{"#ff6b35" if first else "#4a342a"}"/>' for first, d in sorted((
                            (col == 0, "M0 0h2v32H0z" if col == 0 else "M0 0h1v32H0z"),
                            (row == 0, "M0 0h32v2H0z" if row == 0 else "M0 0h32v1H0z"))))
                    (ROOT / f"assets/cells/{kind}{n or ''}-{row}{col}.svg").write_text(
                        '<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="0 0 32 32">'
                        f'<path d="M0 0h32v32H0z" fill="{fill}"/>{text}{lines}</svg>')
    labels = [("play", "Play the sudoku", "#ff6b35", "#1c0b03"), ("repositories", "All repositories", "#120a07", "#fbf3ea")]
    (ROOT / "assets/labels").mkdir(exist_ok=True)
    for file, text, fill, ink in labels:
        path, end = glyphs(text, 15, 18, 27.5, "Inter-SemiBold.ttf")
        width = round(end + 18)
        (ROOT / f"assets/labels/{file}.svg").write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="44" viewBox="0 0 {width} 44">'
            f'<rect x=".5" y=".5" width="{width - 1}" height="43" rx="6" fill="{fill}" stroke="#57392b"/>'
            f'<path d="{path}" fill="{ink}"/></svg>')


    for group in technologies():
        for item in group["items"]:
            start = 36 if item["icon"] else 14
            path, end = glyphs(item["name"], 14, start, 23, "Inter-SemiBold.ttf")
            width = round(end + 14)
            icon = f'<path transform="translate(12 10) scale(.6667)" d="{item["icon"]}" fill="#ff8a5c"/>' if item["icon"] else ""
            (ROOT / f"assets/badges/{slug(item['name'])}.svg").write_text(
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="36" viewBox="0 0 {width} 36">'
                f'<rect x=".5" y=".5" width="{width - 1}" height="35" rx="6" fill="#120a07" stroke="#57392b"/>'
                f'{icon}<path d="{path}" fill="#fbf3ea"/></svg>')


def technologies():
    return json.loads((ROOT / "data/technologies.json").read_text())


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("#", "sharp")).strip("-")


# ---------- README ----------
def board_html(game):
    moves = {m["cell"]: m["number"] for m in game["moves"]}
    rows = []
    for row in range(9):
        cells = []
        for col in range(9):
            cell = row * 9 + col
            spot = f"{row % 3}{col % 3}"
            if game["puzzle"][cell]:
                kind = f"clue{game['puzzle'][cell]}"
            else:
                kind = f"move{moves[cell]}" if cell in moves else "empty"
            number = "" if kind == "empty" else kind[-1]
            image = (f'<img src="assets/cells/{kind}-{spot}.svg" width="30" height="30" align="top" '
                     f'alt="{number or "Empty, " + place(cell)}">')
            if kind == "empty":
                query = urllib.parse.urlencode({
                    "template": "sudoku.yml", "title": f"{TITLE}: {place(cell)}", "square": f"R{row + 1}C{col + 1}"})
                link = f"https://github.com/{REPO}/issues/new?{query}"
                image = f'<a href="{escape(link)}">{image}</a>'
            else:
                # GitHub links a bare picture to its file, so filled squares point back at the board instead.
                image = f'<a href="#sudoku">{image}</a>'
            cells.append(image)
        rows.append("".join(cells))
    return '<p align="center">' + "<br>".join(rows) + "</p>"


def readme(stats, game):
    def label(file, alt, link=None):
        image = f'<img src="assets/labels/{file}.svg" height="44" alt="{alt}">'
        return f'<a href="{link}">{image}</a>' if link else f"<a>{image}</a>"

    def posters(names, width, ranked=False):
        return "\n".join(
            f'<a href="https://github.com/{USER}/{name}"><img src="{draw_poster(name, i if ranked else None)}" '
            f'width="{width}" alt="{name}"></a>' for i, name in enumerate(names, 1))

    left = game["puzzle"].count(0) - len(game["moves"])
    status = f"Game {game['game']}. {left} square{'' if left == 1 else 's'} left."
    if game.get("solved_by") and not game["moves"]:
        status += f" {game['solved_by']} finished the last one."
    if game["moves"]:
        log = "| Last moves | Player |\n| :-- | :-- |\n" + "\n".join(
            f"| {m['number']} at {place(m['cell'])} | [{m['player']}](https://github.com/{urllib.parse.quote(m['player'])}) |"
            for m in reversed(game["moves"][-3:]))
    else:
        log = '<p align="center">No moves yet. The first one is yours.</p>'
    def badge(item):
        # Tools without a public project of their own open the list of repositories.
        link = f"https://github.com/{USER}/{item['repos'][0]}" if item["repos"] else f"https://github.com/{USER}?tab=repositories"
        used = "Used in " + ", ".join(item["repos"]) if item["repos"] else "Part of my toolkit"
        return (f'<a href="{link}"><img src="assets/badges/{slug(item["name"])}.svg" height="36" '
                f'alt="{item["name"]}" title="{item["name"]}. {used}"></a>')

    groups = technologies()
    tech = "\n\n".join(
        f'<details{" open" if i < 2 else ""}>\n<summary><b>{g["group"]}</b> ({len(g["items"])})</summary>\n\n'
        + "\n".join(badge(item) for item in g["items"]) + "\n\n</details>" for i, g in enumerate(groups))
    total = sum(len(g["items"]) for g in groups)
    by_year, by_month = draw_charts(stats)
    numbers = "\n".join(f"| {y} | {n:,} |" for y, n in reversed(stats["years"].items()))
    month_numbers = "\n".join(f"| {date.fromisoformat(m + '-01'):%B %Y} | {n:,} |" for m, n in reversed(stats["months"].items()))
    reach = reach_section()
    season = date.today().year - FIRST_YEAR + 1
    episodes = "\n".join(
        f"| S{season}:E{i} | [**{name}**](https://github.com/{USER}/{name}) | {line} |"
        for i, (name, line) in enumerate(EPISODES, 1))
    days = lambda n: f"{n} day{'' if n == 1 else 's'}"
    return f"""<!-- Built by scripts/profile.py. Edit that file: changes made here are overwritten. -->
<a href="https://github.com/{USER}"><img src="assets/hero.webp" width="100%" alt="Sead Mustafa, {ROLES[0]} and {ROLES[1]}, now streaming. {USERS} on products used internationally."></a>

<h3 align="center"><ins>{ROLES[0]}</ins> &nbsp;/&nbsp; <ins>{ROLES[1]}</ins></h3>

<p align="center"><b>I build products internationally, for international use. More than 200 million people use them.</b></p>

<p align="center">
{label("play", "Play the sudoku", "#sudoku")}
{label("repositories", "All repositories", f"https://github.com/{USER}?tab=repositories")}
</p>

## Continue building

{posters(stats["recent"], "49%")}

## Sudoku

<p align="center">Click an empty square, choose a number and press Create.<br>Everyone who visits plays the same board. A move shows up in about a minute.</p>

{board_html(game)}

<p align="center">{status}</p>

{log}

## Top picks

{posters(PICKS, "23%", ranked=True)}

## Episodes

| Episode | Title | Logline |
| :-- | :-- | :-- |
{episodes}

## Technologies

{total} tools across my projects. Open a group, hover over a badge to see where I used it, or click it to go to the project.

{tech}

## Ratings

<p align="center">
<img src="assets/years.svg" width="400" alt="{by_year}">
<img src="assets/months.svg" width="400" alt="{by_month}">
</p>

| Last 12 months | Active days | Current streak | Longest streak | Repositories |
| --: | --: | --: | --: | --: |
| {stats["contributions"]:,} contributions | {stats["active"]} | {days(stats["current"])} | {days(stats["longest"])} | {stats["repositories"]} |
{reach}
<details>
<summary>See the numbers behind the charts</summary>

| Year | Contributions |
| :-- | --: |
{numbers}

| Month | Contributions |
| :-- | --: |
{month_numbers}

</details>
"""


def main():
    if sys.argv[1:2] == ["static"]:
        return draw_static()
    if sys.argv[1:2] == ["reply"]:
        return send_replies(sys.argv[2])
    game = json.loads(BOARD.read_text()) if BOARD.exists() else new_game(1)
    game, replies = play_open_issues(game)
    BOARD.write_text(json.dumps(game) + "\n")
    stats = json.loads(STATS.read_text()) if STATS.exists() else None
    if stats is None or os.environ.get("GITHUB_EVENT_NAME") != "issues":
        fresh = fetch_stats()
        if fresh != stats or not (ROOT / "assets/hero.webp").exists():
            draw_hero(fresh, date.today())
        stats = fresh
        STATS.write_text(json.dumps(stats, indent=1) + "\n")
        for step in (fetch_traffic, fetch_visits):
            try:
                step()
            except (OSError, ValueError, KeyError) as problem:
                print(f"::warning::{step.__name__} failed: {problem}")
    (ROOT / "README.md").write_text(readme(stats, game))
    if sys.argv[1:]:
        Path(sys.argv[1]).write_text(json.dumps(replies))


if __name__ == "__main__":
    main()
