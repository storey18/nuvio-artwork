"""One film still per folder tile, with the folder name; and wide Stan / Binge wordmarks."""
import glob, io, json, os, sys, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps
from make_art import API, IMG, OUT, get, discover

TILES = OUT / "tiles"
M, T = "movie", "tv"
# folder: (label, kind, title, year, extra filters)
P = {
 "discover-popular": ("Popular", M, "Top Gun: Maverick", 2022), "discover-trending": ("Trending", T, "The Last of Us", 2023),
 "discover-top-rated": ("Top Rated", M, "The Shawshank Redemption", 1994), "discover-classics": ("Classics", M, "Casablanca", 1943),
 "discover-hidden-gems": ("Hidden Gems", M, "Hell or High Water", 2016), "discover-best-picture": ("Best Picture Winners", M, "Gladiator", 2000),
 "genres-action": ("Action", M, "Mad Max: Fury Road", 2015), "genres-animation": ("Animation", M, "Spider-Man: Into the Spider-Verse", 2018),
 "genres-anime": ("Anime", M, "Your Name.", 2016), "genres-comedy": ("Comedy", M, "Dumb and Dumber", 1994),
 "genres-crime": ("Crime", M, "Heat", 1995), "genres-documentary": ("Documentary", M, "Free Solo", 2018),
 "genres-drama": ("Drama", M, "Seven Pounds", 2008), "genres-family": ("Family", M, "Home Alone", 1990),
 "genres-fantasy": ("Fantasy", M, "The Lord of the Rings: The Fellowship of the Ring", 2001), "genres-history": ("History", M, "Braveheart", 1995),
 "genres-horror": ("Horror", M, "The Shining", 1980), "genres-music": ("Music", M, "Bohemian Rhapsody", 2018),
 "genres-mystery": ("Mystery", M, "Knives Out", 2019), "genres-talk": ("Talk", T, "The Graham Norton Show", 2007),
 "genres-reality": ("Reality", T, "Survivor", 2000), "genres-romance": ("Romance", M, "The Notebook", 2004),
 "genres-thriller": ("Thriller", M, "No Country for Old Men", 2007), "genres-tv": ("TV", T, "Yellowstone", 2018),
 "genres-war": ("War", M, "1917", 2019), "genres-western": ("Western", M, "The Good, the Bad and the Ugly", 1966),
 "themes-time-travel": ("Time Travel", M, "Back to the Future", 1985), "themes-revenge": ("Revenge", M, "John Wick", 2014),
 "themes-spy": ("Spy", M, "Casino Royale", 2006), "themes-magic": ("Magic", M, "Harry Potter and the Prisoner of Azkaban", 2004),
 "themes-k-drama": ("K-Drama", T, "Crash Landing on You", 2019), "themes-treasure-hunt": ("Treasure Hunt", M, "Raiders of the Lost Ark", 1981),
 "themes-romantic-comedy": ("Romantic Comedy", M, "10 Things I Hate About You", 1999), "themes-coming-of-age": ("Coming of Age", M, "Stand by Me", 1986),
 "themes-superhero": ("Superhero", M, "The Dark Knight", 2008), "themes-space": ("Space", M, "Interstellar", 2014),
 "themes-martial-arts": ("Martial Arts", M, "Crouching Tiger, Hidden Dragon", 2000), "themes-vampire": ("Vampire", M, "Interview with the Vampire", 1994),
 "themes-satire": ("Satire", M, "The Truman Show", 1998),
 "decades-2020s": ("2020s", M, "Oppenheimer", 2023), "decades-2010s": ("2010s", M, "Inception", 2010), "decades-2000s": ("2000s", M, "The Departed", 2006),
 "decades-1990s": ("1990s", M, "Jurassic Park", 1993), "decades-1980s": ("1980s", M, "Top Gun", 1986), "decades-1970s": ("1970s", M, "Jaws", 1975),
 "decades-1960s": ("1960s", M, "Lawrence of Arabia", 1962), "decades-1950s": ("1950s", M, "Rear Window", 1954),
 "world-brazilian": ("Brazilian", M, "City of God", 2002), "world-chinese": ("Chinese", M, "Hero", 2002),
 "world-french": ("French", M, "Amélie", 2001), "world-german": ("German", M, "Das Boot", 1981),
 "world-indian": ("Indian", M, "RRR", 2022), "world-italian": ("Italian", M, "Life Is Beautiful", 1997),
 "world-japanese": ("Japanese", M, "Seven Samurai", 1954), "world-korean": ("Korean", M, "Parasite", 2019),
 "world-latin-american": ("Latin American", M, "The Secret in Their Eyes", 2009), "world-nordic": ("Nordic", M, "Another Round", 2020),
 "world-russian": ("Russian", M, "Come and See", 1985), "world-spanish": ("Spanish", M, "Pan's Labyrinth", 2006),
 "world-turkish": ("Turkish", M, "Miracle in Cell No. 7", 2019),
}
LANG = {"brazilian": "pt", "chinese": "zh", "french": "fr", "german": "de", "indian": "te", "italian": "it", "japanese": "ja", "korean": "ko",
        "latin-american": "es", "nordic": "da", "russian": "ru", "spanish": "es", "turkish": "tr", "k-drama": "ko", "martial-arts": "zh", "anime": "ja"}
norm = lambda s: "".join(ch for ch in s.lower() if ch.isalnum())

def backdrop(slug, kind, title, year):
    lang = next((v for k, v in LANG.items() if slug.endswith(k)), None)
    dates = ("primary_release_date" if kind == M else "first_air_date")
    seen = []
    for page in range(1, 7):
        q = {"sort_by": "vote_count.desc", dates + ".gte": f"{year-1}-01-01", dates + ".lte": f"{year+1}-12-31", "page": page}
        if lang: q["with_original_language"] = lang
        if slug == "genres-talk": q["with_genres"] = "10767"
        if slug == "genres-reality": q["with_genres"] = "10764"
        if slug == "genres-documentary": q["with_genres"] = "99"
        res = discover(kind, q)
        for r in res:
            name = r.get("title") or r.get("name") or ""
            seen.append(name)
            if norm(name) == norm(title) and r.get("backdrop_path"):
                return r["backdrop_path"]
        if not res: break
    raise LookupError(f"{title} not in {len(set(seen))} results, e.g. {seen[:4]}")

FONT = next(iter(sorted(glob.glob("/usr/share/fonts/**/Inter-Bold.*", recursive=True))), None) or \
       next(iter(sorted(glob.glob("/usr/share/fonts/**/Inter*.tt*", recursive=True))), None)

def tile(im, label):
    im = ImageOps.fit(im.convert("RGB"), (1280, 720), Image.LANCZOS, centering=(0.5, 0.35))
    ramp = Image.new("L", (1, 720)); ramp.putdata([int(255 * (0.94 - 0.80 * max(0, (y - 230) / 490) ** 1.15)) for y in range(720)])
    im = Image.composite(im, Image.new("RGB", im.size, (8, 9, 12)), ramp.resize(im.size))
    size = 116
    while True:
        f = ImageFont.truetype(FONT, size)
        if f.getlength(label) <= 1130: break
        size -= 4
    ImageDraw.Draw(im).text((72, 648), label, font=f, fill=(255, 255, 255), anchor="ls")
    return im

def one(item):
    slug, (label, kind, title, year) = item
    out = TILES / f"{slug}.jpg"
    if out.exists() and not os.environ.get("REBUILD"): return None
    try:
        tile(Image.open(io.BytesIO(get(IMG + "w1280" + backdrop(slug, kind, title, year)))), label).save(out, quality=88)
    except Exception as e:
        return f"{slug}: {e}"

def wordmark(name, pid, colour):
    """The service's own white lettering, lifted from its icon on to a transparent wide canvas."""
    data = json.loads(get(API + "providers?type=movie&watch_region=AU"))["providers"]
    path = next(p["logo_path"] for p in data if p["provider_id"] == pid)
    icon = Image.open(io.BytesIO(get(IMG + "original" + path))).convert("RGB"); print(name, "icon", icon.size)
    r, g, b = icon.split()
    a = ImageChops.darker(ImageChops.darker(r, g), b)
    a = a.resize((a.width * 1600 // a.height, 1600), Image.LANCZOS).point(lambda v: max(0, min(255, int((v - 95) * 255 / 110))))
    a = a.crop(a.point(lambda v: 255 if v > 60 else 0).getbbox())
    for kind, fill, w in (("cover", colour, 700), ("title", (255, 255, 255), 1000)):
        m = a.resize((w, a.height * w // a.width), Image.LANCZOS)
        art = Image.new("RGBA", m.size, fill + (0,)); art.putalpha(m)
        if kind == "cover":
            c = Image.new("RGBA", (1280, 720), fill + (0,)); c.paste(art, ((1280 - w) // 2, (720 - m.height) // 2)); art = c
        art.save(OUT / f"{name}-{kind}.png")

if __name__ == "__main__":
    TILES.mkdir(parents=True, exist_ok=True); print("font", FONT)
    for w in (("stan", 21, (0, 134, 255)), ("binge", 385, (255, 255, 255))):
        try: wordmark(*w)
        except Exception as e: print("FAILED", w[0], e)
    with ThreadPoolExecutor(4) as ex:
        bad = [r for r in ex.map(one, P.items()) if r]
    print(len(P) - len(bad), "tiles ok"); print("\n".join(bad))
    (OUT / "last-run.txt").write_text("\n".join(bad) or "all ok")
