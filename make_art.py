"""Builds poster-wall artwork for Nuvio folders from the titles currently in each row."""
import io, json, os, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance

API = "https://aiometadata.forthewizards.uk/api/tmdb/discover/"
IMG = "https://image.tmdb.org/t/p/"
OUT = Path(__file__).parent / "art"
W, H = 1920, 1080
MOVIE, TV = {"with_release_type": "4|5|6"}, {"with_status": "0|3|4|5"}

def service(pid):
    base = {"sort_by": "popularity.desc", "watch_region": "AU", "with_watch_providers": pid}
    return [("movie", {**base, "vote_count.gte": 50, **MOVIE}), ("tv", {**base, "vote_count.gte": 25, **TV})]

ROWS = {
    "stan": {"logo": 21, "queries": service("21")},
    "binge": {"logo": 385, "queries": service("385|2804")},
    "hidden-gems": {"queries": [
        ("movie", {"sort_by": "popularity.desc", "vote_count.gte": 300, "vote_count.lte": 1800, "vote_average.gte": 7.4,
                   "primary_release_date.gte": "1990-01-01", "primary_release_date.lte": "2023-12-31",
                   "with_original_language": "en", "without_genres": "16|10402|10770", **MOVIE}),
        ("tv", {"sort_by": "popularity.desc", "vote_count.gte": 80, "vote_count.lte": 600, "vote_average.gte": 8,
                "first_air_date.gte": "2000-01-01", "first_air_date.lte": "2023-12-31", "with_original_language": "en",
                "without_genres": "16|10762|10763|10764|10766|10767", **TV})]},
    "war": {"queries": [("movie", {"sort_by": "vote_count.desc", "with_genres": "10752", "without_genres": "16|878", "vote_count.gte": 500, **MOVIE}),
                        ("tv", {"sort_by": "vote_count.desc", "with_genres": "10768", "with_keywords": "1956", "without_genres": "16|10765", "vote_count.gte": 25, **TV})]},
    "classics": {"queries": [("movie", {"sort_by": "vote_count.desc", "primary_release_date.lte": "1979-12-31", "without_genres": "16", "vote_average.gte": 7.3, **MOVIE}),
                             ("movie", {"sort_by": "vote_count.desc", "primary_release_date.lte": "1965-12-31", "without_genres": "16", "vote_average.gte": 7.3, **MOVIE})]},
    # TMDB ids of recent Best Picture winners are looked up by title and year.
    "best-picture": {"titles": [("Anora", 2024), ("Oppenheimer", 2023), ("Everything Everywhere All at Once", 2022), ("CODA", 2021),
        ("Nomadland", 2021), ("Parasite", 2019), ("Green Book", 2018), ("The Shape of Water", 2017), ("Moonlight", 2016),
        ("Spotlight", 2015), ("12 Years a Slave", 2013), ("Argo", 2012), ("The Hurt Locker", 2008), ("Slumdog Millionaire", 2008),
        ("No Country for Old Men", 2007), ("The Departed", 2006), ("Gladiator", 2000), ("American Beauty", 1999), ("Titanic", 1997),
        ("Braveheart", 1995), ("Forrest Gump", 1994), ("Schindler's List", 1993), ("Unforgiven", 1992),
        ("The Silence of the Lambs", 1991), ("Platoon", 1986), ("Amadeus", 1984), ("Rocky", 1976), ("The Godfather", 1972)]},
}

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "nuvio-artwork"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read()

def discover(kind, params):
    return json.loads(get(API + "preview?" + urllib.parse.urlencode({"type": kind, **params})))["results"]

def best_picture(titles):
    found = {}
    def year(y):
        q = {"primary_release_year": y, "sort_by": "vote_count.desc", "vote_count.gte": 900}
        return discover("movie", q)
    wanted = {t for t, _ in titles}
    with ThreadPoolExecutor(4) as ex:
        for res in ex.map(year, sorted({y for _, y in titles})):
            for r in res:
                if r["title"] in wanted and r.get("poster_path"):
                    found.setdefault(r["title"], r["poster_path"])
    return [found[t] for t, _ in titles if t in found]

def posters(row):
    if "titles" in row:
        paths = best_picture(row["titles"])
    else:
        lists = [[r["poster_path"] for r in discover(k, p) if r.get("poster_path")] for k, p in row["queries"]]
        paths = [p for pair in zip(*lists) for p in pair]
    paths = list(dict.fromkeys(paths))
    with ThreadPoolExecutor(6) as ex:
        return [Image.open(io.BytesIO(b)).convert("RGB") for b in ex.map(lambda p: get(IMG + "w342" + p), paths)]

def rounded(im, size, r):
    im = im.resize(size, Image.LANCZOS)
    mask = Image.new("L", (size[0] * 2, size[1] * 2), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0] * 2 - 1, size[1] * 2 - 1), r * 2, fill=255)
    im = im.convert("RGBA"); im.putalpha(mask.resize(size, Image.LANCZOS))
    return im

def wall(tiles):
    """Tilted wall of posters, fading to black at the left where Nuvio prints its text."""
    tw, th, gap = 232, 348, 18
    cols, rows = 13, 6
    sheet = Image.new("RGBA", (cols * (tw + gap), rows * (th + gap)), (8, 9, 12, 255))
    cache = [rounded(t, (tw, th), 14) for t in tiles]
    n = len(cache)
    step = next(s for s in (5, 7, 3, 11, 1) if n % s or n == 1) if n > 1 else 1
    for c in range(cols):
        for r in range(rows):
            t = cache[(c * step + r * (cols // 2 + 2)) % n]
            y = r * (th + gap) - (th // 2 if c % 2 else 0)
            sheet.paste(t, (c * (tw + gap), y), t)
    sheet = sheet.rotate(-9, resample=Image.BICUBIC, expand=True)
    x, y = (sheet.width - W) // 2, (sheet.height - H) // 2
    im = ImageEnhance.Brightness(sheet.crop((x, y, x + W, y + H)).convert("RGB")).enhance(0.92)
    fade = Image.new("L", (W, 1))
    fade.putdata([int(255 * (0.06 + 0.94 * min(1, max(0, (i / W - 0.05) / 0.68)) ** 1.25)) for i in range(W)])
    low = Image.new("L", (1, H))
    low.putdata([int(255 * (1 - 0.6 * max(0, (j / H - 0.6) / 0.4))) for j in range(H)])
    from PIL import ImageChops
    mask = ImageChops.multiply(fade.resize((W, H)), low.resize((W, H)))
    return Image.composite(im, Image.new("RGB", (W, H), (8, 9, 12)), mask)

def main():
    OUT.mkdir(exist_ok=True); failed = []
    for name, row in ROWS.items():
        try:
            tiles = posters(row)
            if len(tiles) < 12:
                raise RuntimeError(f"only {len(tiles)} posters")
            wall(tiles).save(OUT / f"{name}.jpg", quality=86)
            print(name, len(tiles), "posters")
        except Exception as e:      # keep last month's picture if a source is down
            failed.append(name); print(name, "FAILED:", e, file=sys.stderr)
    if len(failed) == len(ROWS):
        sys.exit(1)

if __name__ == "__main__":
    main()
