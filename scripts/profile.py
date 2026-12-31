"""Builds the profile README: live projects and stats, plus a sudoku that visitors play through issues.

Run by .github/workflows/profile.yml. Needs GITHUB_TOKEN and GITHUB_REPOSITORY.
"""
import json
import os
import random
import re
import sys
import urllib.parse
import urllib.request
from datetime import date
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
USER = "seadmustafa"
REPO = os.environ.get("GITHUB_REPOSITORY", f"{USER}/{USER}")
SITE = "https://seadmustafa.github.io"
BOARD = ROOT / "data/sudoku.json"
STATS = ROOT / "data/stats.json"
FIRST_YEAR = 2016
CLUES = 36
TITLE = "Sudoku move"

PICKS = ["polyglot-bank", "dino-rush-ar", "Teamviewer", "JobFinder"]
EPISODES = [
    ("polyglot-bank", "A digital bank built as microservices in six languages"),
    ("cited-rag", "Ask your documents a question and see the page each answer came from"),
    ("mobility-logistics-system", "Booking and operations for a coach line between Albania, Italy and France"),
    ("FT_Platform", "One platform for seven restaurant branches in Tirana, from order to receipt"),
    ("dino-rush-ar", "A T-Rex that bursts out of your floor in augmented reality"),
    ("JobFinder", "Finds new developer jobs and sends them to your WhatsApp"),
]
CAST = ["Java", "Spring Boot", "React", "TypeScript", "Kotlin", "Go", "Python", "PostgreSQL"]


# ---------- GitHub ----------
def api(path, body=None, method=None):
    request = urllib.request.Request(
        f"https://api.github.com/{path}",
        data=json.dumps(body).encode() if body is not None else None,
        method=method,
        headers={
            "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def fetch_stats():
    query = """query($u:String!){user(login:$u){contributionsCollection{contributionCalendar{
      totalContributions weeks{contributionDays{date contributionCount}}}}}}"""
    answer = api("graphql", {"query": query, "variables": {"u": USER}})
    calendar = answer["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = [d for w in calendar["weeks"] for d in w["contributionDays"]]
    current, longest = streaks([(d["date"], d["contributionCount"]) for d in days])
    repos = api(f"users/{USER}/repos?sort=pushed&per_page=100&type=owner")
    skip = {*PICKS, USER, f"{USER}.github.io"}
    recent = [r["name"] for r in repos if not r["fork"] and not r["archived"] and r["name"] not in skip]
    return {
        "contributions": calendar["totalContributions"],
        "current": current,
        "longest": longest,
        "repositories": api(f"users/{USER}")["public_repos"],
        "recent": recent[:4],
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
    pen.text((152, 144), "Now streaming", ember, font(sans, 40), anchor="ls")
    for word, y in (("SEAD", 412), ("MUSTAFA", 668)):
        pen.text((88, y), word, cream, font("Anton-Regular.ttf", 256), anchor="ls")
    badge = f"Season {today.year - FIRST_YEAR + 1}"
    small = font(sans, 37)
    width = pen.textlength(badge, small) + 44
    pen.rounded_rectangle((96, 724, 96 + width, 792), 12, outline="#ff6b35", width=4)
    pen.text((118, 771), badge, ember, small, anchor="ls")
    x = 96 + width + 40
    for word in (f"{stats['repositories']} repositories", "Java"):
        pen.text((x, 771), word, cream, small, anchor="ls")
        x += pen.textlength(word, small) + 40
    for line, y in (("Full stack developer in Istanbul.", 864), ("Java and Spring Boot at the core.", 920)):
        pen.text((96, y), line, cream, font(sans, 38), anchor="ls")
    picture.save(ROOT / "assets/hero.webp", quality=90, method=6)


def glyphs(text, size, x, y, name):
    """Text as an SVG path, because a README picture can't load a web font."""
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen
    from fontTools.ttLib import TTFont

    font = TTFont(ROOT / "assets/fonts" / name)
    shapes, cmap, scale = font.getGlyphSet(), font.getBestCmap(), size / font["head"].unitsPerEm
    pen = SVGPathPen(shapes, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
    for char in text:
        glyph = shapes[cmap.get(ord(char), ".notdef")]
        glyph.draw(TransformPen(pen, (scale, 0, 0, -scale, x, y)))
        x += glyph.width * scale
    return pen.getCommands(), x


def draw_poster(repo, rank=None):
    known = json.loads((ROOT / "data/posters.json").read_text())
    look = known.get(repo) or {
        "title": re.sub(r"[-_]+", " ", repo).upper(), "from": "#ff6b35", "to": "#120a07",
        "art": '<path d="M206 34v76l64-38z" fill="#fff"/>',
    }
    size = 32
    while glyphs(look["title"], size, 0, 0, "Anton-Regular.ttf")[1] > 288:
        size -= 1
    title = glyphs(look["title"], size, 16, 164, "Anton-Regular.ttf")[0]
    number = f'<path d="{glyphs(str(rank), 58, 16, 66, "Anton-Regular.ttf")[0]}" fill="#fff"/>' if rank else ""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 180" width="640" height="360">'
        f'<defs><linearGradient id="g" x1="1" y1="0" x2="0" y2="1"><stop stop-color="{look["from"]}"/>'
        f'<stop offset="1" stop-color="{look["to"]}"/></linearGradient><clipPath id="c">'
        '<rect width="320" height="180" rx="8"/></clipPath></defs><g clip-path="url(#c)">'
        f'<path d="M0 0h320v180H0z" fill="url(#g)"/>{look["art"]}'
        f'<path d="{title}" fill="#fff" stroke="{look["to"]}" stroke-width="6" paint-order="stroke"/>{number}</g></svg>'
    )
    path = f"assets/posters/{repo}{f'-{rank}' if rank else ''}.svg"
    (ROOT / "assets/posters").mkdir(exist_ok=True)
    (ROOT / path).write_text(svg)
    return path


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
    labels = [("play", "Play the sudoku", "#ff6b35", "#1c0b03"), ("website", "Website", "#120a07", "#fbf3ea"),
              ("repositories", "All repositories", "#120a07", "#fbf3ea")]
    labels += [(f"cast-{slug(name)}", name, "#120a07", "#fbf3ea") for name in CAST]
    (ROOT / "assets/labels").mkdir(exist_ok=True)
    for file, text, fill, ink in labels:
        path, end = glyphs(text, 15, 18, 27.5, "Inter-SemiBold.ttf")
        width = round(end + 18)
        (ROOT / f"assets/labels/{file}.svg").write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="44" viewBox="0 0 {width} 44">'
            f'<rect x=".5" y=".5" width="{width - 1}" height="43" rx="6" fill="{fill}" stroke="#57392b"/>'
            f'<path d="{path}" fill="{ink}"/></svg>')


def slug(name):
    return name.lower().replace(" ", "-")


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
            image = (f'<img src="assets/cells/{kind}-{spot}.svg" width="32" height="32" align="top" '
                     f'alt="{number or "Empty, " + place(cell)}">')
            if kind == "empty":
                query = urllib.parse.urlencode({
                    "template": "sudoku.yml", "title": f"{TITLE}: {place(cell)}", "square": f"R{row + 1}C{col + 1}"})
                link = f"https://github.com/{REPO}/issues/new?{query}"
                image = f'<a href="{escape(link)}">{image}</a>'
            else:
                # GitHub links a bare picture to its file. An empty link target keeps filled squares inert.
                image = f"<a>{image}</a>"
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
    season = date.today().year - FIRST_YEAR + 1
    episodes = "\n".join(
        f"| S{season}:E{i} | [**{name}**](https://github.com/{USER}/{name}) | {line} |"
        for i, (name, line) in enumerate(EPISODES, 1))
    days = lambda n: f"{n} day{'' if n == 1 else 's'}"
    return f"""<!-- Built by scripts/profile.py. Edit that file: changes made here are overwritten. -->
<a href="https://github.com/{USER}"><img src="assets/hero.webp" width="100%" alt="Sead Mustafa, now streaming. Full stack developer in Istanbul, with Java and Spring Boot at the core."></a>

<p align="center">
{label("play", "Play the sudoku", "#sudoku")}
{label("website", "Website", SITE)}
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

{posters(PICKS, "24%", ranked=True)}

## Episodes

| Episode | Title | Logline |
| :-- | :-- | :-- |
{episodes}

## Cast

{chr(10).join(label(f"cast-{slug(name)}", name) for name in CAST)}

## Ratings

| Contributions, last year | Current streak | Longest streak, last year | Repositories |
| --: | --: | --: | --: |
| {stats["contributions"]:,} | {days(stats["current"])} | {days(stats["longest"])} | {stats["repositories"]} |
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
    (ROOT / "README.md").write_text(readme(stats, game))
    if sys.argv[1:]:
        Path(sys.argv[1]).write_text(json.dumps(replies))


if __name__ == "__main__":
    main()
