"""
Generuje czarno-białe grafiki SVG do README:

    banner            – imię i nazwisko z migającym kursorem (jedna wersja)
    btn-<nazwa>       – przyciski z ikonami (wersje -dark i -light)
    activity          – kontrybucje z ostatnich 365 dni (wersje -dark i -light)

GitHub nie wczytuje czcionek w SVG, więc cały tekst jest zamieniany na ścieżki
(Geologica i JetBrains Mono, wycinki w assets/fonts). Ikony w assets/icons
pochodzą z Simple Icons (CC0).

Użycie:
    python scripts/profile_assets.py                              # wszystko, prawdziwe dane
    python scripts/profile_assets.py --static                     # bez aktywności, nie potrzebuje sieci
    python scripts/profile_assets.py --sample --out /tmp/podglad  # przykładowa aktywność (tylko podgląd)
"""

import argparse
import datetime as dt
import json
import os
import random
import re
import sys
import urllib.request
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "assets" / "fonts"
ICONS = ROOT / "assets" / "icons"
USERNAME = os.environ.get("GH_USERNAME", "RobertBudnik")
TOKEN = os.environ.get("GITHUB_TOKEN", "")

NAME = "Robert Budnik"
TAGLINE = "Tworzę RootLab i uczę się pentestów"
BUTTONS = [("youtube", "YouTube"), ("instagram", "Instagram"), ("tiktok", "TikTok"),
           ("linkedin", "LinkedIn"), ("tryhackme", "TryHackMe")]

MONTHS = ["sty", "lut", "mar", "kwi", "maj", "cze", "lip", "sie", "wrz", "paź", "lis", "gru"]

THEMES = {
    "dark": {"card": "#0f1114", "deep": "#0b0d10", "line": "#30363d", "soft": "#1c2027",
             "strong": "#f2f3f5", "muted": "#9aa1ab", "dim": "#8a919c", "bar": "#5c636e"},
    "light": {"card": "#ffffff", "deep": "#f7f8fa", "line": "#d0d5db", "soft": "#e9ebef",
              "strong": "#07080a", "muted": "#5b626d", "dim": "#656c77", "bar": "#a3a9b2"},
}

W = 900
RADIUS = 22


def fmt(v):
    return f"{v:.1f}".rstrip("0").rstrip(".")


def esc(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


class Face:
    def __init__(self, *files):
        self.fonts = [TTFont(FONTS / f) for f in files]
        self.upm = self.fonts[0]["head"].unitsPerEm
        self.cmaps = [f.getBestCmap() for f in self.fonts]
        self.glyphsets = [f.getGlyphSet() for f in self.fonts]

    def glyph(self, ch):
        for cmap, gs in zip(self.cmaps, self.glyphsets):
            if ord(ch) in cmap:
                return gs[cmap[ord(ch)]], gs
        return self.glyph("?")

    def width(self, text, size, tracking=0.0):
        scale = size / self.upm
        return sum(self.glyph(c)[0].width * scale for c in text) + tracking * size * max(len(text) - 1, 0)

    def path(self, text, size, x, y, fill, tracking=0.0, anchor="start", extra=""):
        if anchor == "middle":
            x -= self.width(text, size, tracking) / 2
        elif anchor == "end":
            x -= self.width(text, size, tracking)
        scale = size / self.upm
        parts = []
        for ch in text:
            g, gs = self.glyph(ch)
            pen = SVGPathPen(gs, ntos=fmt)
            g.draw(TransformPen(pen, (scale, 0, 0, -scale, x, y)))
            if pen.getCommands():
                parts.append(pen.getCommands())
            x += g.width * scale + tracking * size
        if not parts:
            return ""
        return f'<path fill="{fill}"{extra} d="{" ".join(parts)}"/>'


def geo(weight):
    return Face(f"geologica-{weight}-latin.ttf", f"geologica-{weight}-latin-ext.ttf")


G900, G600, G300 = geo(900), geo(600), geo(300)
MONO = Face("jetbrainsmono-400.ttf")


def svg(height, label, body, style="", width=W):
    style = f"<style>{style}</style>\n" if style else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'role="img" aria-label="{esc(label)}">\n<title>{esc(label)}</title>\n{style}{body}\n</svg>\n'
    )


def card(height, t, w=W, r=RADIUS):
    return (f'<rect x="0.5" y="0.5" width="{w - 1}" height="{height - 1}" rx="{r}" '
            f'fill="{t["card"]}" stroke="{t["line"]}"/>')


def banner():
    """Czarny baner, ten sam w obu motywach."""
    t, h, size, track = THEMES["dark"], 260, 108, -0.035
    name_w = G900.width(NAME, size, track)
    x = (W - name_w - 48) / 2
    body = [card(h, t),
            G900.path(NAME, size, x, 142, t["strong"], tracking=track),
            f'<rect class="cursor" x="{fmt(x + name_w + 14)}" y="64" width="34" height="78" fill="{t["strong"]}"/>',
            G300.path(TAGLINE, 34, W / 2, 206, t["muted"], anchor="middle")]
    style = (".cursor{animation:blink 1.1s steps(1) infinite}@keyframes blink{50%{opacity:0}}"
             "@media (prefers-reduced-motion:reduce){.cursor{animation:none}}")
    return svg(h, f"{NAME}. {TAGLINE}", "\n".join(body), style)


def button(t, icon, label):
    h, size = 40, 15
    d = re.search(r'<path d="([^"]+)"', (ICONS / f"{icon}.svg").read_text(encoding="utf-8")).group(1)
    w = round(14 + 18 + 9 + G600.width(label, size) + 16)
    body = [card(h, t, w=w, r=10),
            f'<path transform="translate(14 11) scale(.75)" fill="{t["strong"]}" d="{d}"/>',
            G600.path(label, size, 41, 25.5, t["strong"])]
    return svg(h, label, "\n".join(body), width=w)


def activity(t, days):
    counts = [c for _, c in days]
    total, active, peak = sum(counts), sum(1 for c in counts if c), max(counts) if counts else 0
    rec_i = max(range(len(counts)), key=lambda i: (counts[i], i)) if peak else None

    def date_pl(d):
        return f"{d.day} {MONTHS[d.month - 1]} {d.year}"

    top, h = 24, 328
    body = [card(h, t)]
    body.append(f'<rect x="24.5" y="{top + 0.5}" width="{W - 49}" height="{h - top - 24 - 1}" rx="14" fill="{t["deep"]}" stroke="{t["soft"]}"/>')
    stats = [(str(total), "kontrybucje w ostatnim roku"),
             (str(peak), f"rekordowy dzień · {date_pl(days[rec_i][0])}" if peak else "rekordowy dzień"),
             (str(active), "aktywne dni")]
    x = 52
    for num, lab in stats:
        body.append(G900.path(num, 50, x - 2, top + 72, t["strong"], tracking=-0.03))
        body.append(G300.path(lab, 16, x, top + 98, t["muted"]))
        x += max(G900.width(num, 50, -0.03), G300.width(lab, 16)) + 56

    left, right = 52, W - 52
    mid, amp = top + 192, 44
    for gy in (mid - amp, mid, mid + amp):
        body.append(f'<rect x="{left}" y="{gy}" width="{right - left}" height="1" fill="{t["soft"]}"/>')
    step = (right - left) / max(len(days), 1)
    bw = max(step * 0.6, 1)
    for i, c in enumerate(counts):
        if not c:
            continue
        x = left + i * step + (step - bw) / 2
        hh = max(3.0, c / peak * amp * 2)
        color = t["strong"] if i == rec_i else t["bar"]
        body.append(f'<rect x="{fmt(x)}" y="{fmt(mid - hh / 2)}" width="{fmt(bw)}" height="{fmt(hh)}" rx="{fmt(bw / 2)}" fill="{color}"/>')
    if rec_i is not None:
        rx = left + rec_i * step + step / 2
        lab = f"rekord: {peak}"
        lw = MONO.width(lab, 12)
        lx = min(max(rx - lw / 2, left), right - lw)
        body.append(MONO.path(lab, 12, lx, mid - amp - 10, t["strong"]))
    for i, (d, _) in enumerate(days):
        if d.day == 1:
            x = left + i * step
            if x < right - 24:
                body.append(MONO.path(MONTHS[d.month - 1], 12, x, mid + amp + 30, t["dim"]))
    label = (f"Aktywność, ostatnie 365 dni: {total} kontrybucji, rekordowy dzień {peak}"
             + (f" ({date_pl(days[rec_i][0])})" if peak else "") + f", {active} aktywnych dni")
    return svg(h, label, "\n".join(body))


def fetch_days():
    """Kalendarz kontrybucji z GraphQL; zapasowo z publicznej strony profilu."""
    if TOKEN:
        query = (
            'query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{'
            "weeks{contributionDays{date contributionCount}}}}}}"
        )
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=json.dumps({"query": query, "variables": {"login": USERNAME}}).encode(),
            headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.load(resp)
            weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
            days = [(dt.date.fromisoformat(d["date"]), d["contributionCount"]) for wk in weeks for d in wk["contributionDays"]]
            return sorted(days)[-365:]
        except Exception as e:  # noqa: BLE001
            print(f"GraphQL niedostępne ({e}), próbuję strony profilu.")

    url = f"https://github.com/users/{USERNAME}/contributions"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "profile-assets"}), timeout=30) as resp:
        html = resp.read().decode("utf-8")
    tips = dict(re.findall(r'<tool-tip[^>]*\bfor="([^"]+)"[^>]*>([^<]*)</tool-tip>', html))
    days = []
    for tag in re.findall(r"<td\b[^>]*\bdata-date=[^>]*>", html):
        date = re.search(r'data-date="([^"]+)"', tag).group(1)
        cid = re.search(r'\bid="([^"]+)"', tag)
        m = re.match(r"\s*(\d+) contribution", tips.get(cid.group(1), "") if cid else "")
        days.append((dt.date.fromisoformat(date), int(m.group(1)) if m else 0))
    if not days:
        raise RuntimeError("Nie udało się odczytać kalendarza kontrybucji.")
    return sorted(days)[-365:]


def sample_days():
    rnd = random.Random(7)
    today = dt.date.today()
    return [(today - dt.timedelta(days=364 - i), rnd.choice([0, 0, 1, 2, 3, 5, 9]) if rnd.random() < 0.4 else 0)
            for i in range(365)]


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    old = path.read_text(encoding="utf-8") if path.exists() else None
    if old != content:
        path.write_text(content, encoding="utf-8")
        print(f"zapisano {path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", help="katalog wyjściowy (domyślnie assets/)")
    ap.add_argument("--static", action="store_true", help="bez aktywności (nie potrzebuje sieci)")
    ap.add_argument("--sample", action="store_true", help="przykładowe dane – tylko z --out, do podglądu")
    args = ap.parse_args()
    if args.sample and not args.out:
        sys.exit("--sample wymaga --out, żeby przykładowe dane nie trafiły do assets/.")
    out = Path(args.out) if args.out else ROOT / "assets"

    write(out / "banner.svg", banner())
    for mode, t in THEMES.items():
        for icon, label in BUTTONS:
            write(out / f"btn-{icon}-{mode}.svg", button(t, icon, label))

    if args.static:
        return
    try:
        days = sample_days() if args.sample else fetch_days()
    except Exception as e:  # noqa: BLE001
        sys.exit(f"Brak danych aktywności: {e}")
    for mode, t in THEMES.items():
        write(out / f"activity-{mode}.svg", activity(t, days))


if __name__ == "__main__":
    main()
