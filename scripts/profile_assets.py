"""
Generuje czarno-białe grafiki SVG do README:

    banner            – imię i nazwisko, kula z kropek, migający kursor (jedna wersja)
    cover-<nazwa>     – okładki RootLab i etycznyhacker.sh (jedna wersja)
    btn-<nazwa>       – klikalne przyciski z ikonami (wersje -dark i -light)
    tag-<nazwa>       – etykiety narzędzi z ikonami (wersje -dark i -light)
    activity          – kontrybucje z ostatnich 365 dni, tydzień po tygodniu (-dark i -light)

GitHub nie wczytuje czcionek w SVG, więc cały tekst jest zamieniany na ścieżki
(Geologica i JetBrains Mono, wycinki w assets/fonts). Ikony w assets/icons
pochodzą z Simple Icons (CC0); nmap, email i download są własne.

Użycie:
    python scripts/profile_assets.py                              # wszystko, prawdziwe dane
    python scripts/profile_assets.py --static                     # bez aktywności, nie potrzebuje sieci
    python scripts/profile_assets.py --sample --out /tmp/podglad  # przykładowa aktywność (tylko podgląd)
"""

import argparse
import datetime as dt
import json
import math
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
           ("linkedin", "LinkedIn"), ("tryhackme", "TryHackMe"), ("email", "Napisz do mnie")]
PRIMARY = [("download", "Pobierz RootLab")]
TAGS = [("nmap", "Nmap"), ("wireshark", "Wireshark"), ("metasploit", "Metasploit"),
        ("kalilinux", "Kali"), ("ubuntu", "Ubuntu"), ("redhat", "Red Hat"), ("python", "Python")]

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


def halftone(shade, x0, y0, x1, y1, step=11, rmax=4.6):
    """Siatka kropek; shade(x, y) w zakresie 0-1 decyduje o ich wielkości i jasności."""
    out = []
    for j in range(int((y1 - y0) / step) + 1):
        for i in range(int((x1 - x0) / step) + 1):
            x, y = x0 + i * step + (step / 2 if j % 2 else 0), y0 + j * step
            v = shade(x, y)
            if v > 0.04:
                out.append(f'<circle cx="{fmt(x)}" cy="{fmt(y)}" r="{fmt(0.7 + v * (rmax - 0.7))}" '
                           f'opacity="{0.25 + 0.75 * v:.2f}"/>')
    return f'<g fill="#f2f3f5">{"".join(out)}</g>'


def sphere(cx, cy, r):
    def shade(x, y):
        dx, dy = (x - cx) / r, (y - cy) / r
        d = dx * dx + dy * dy
        if d > 1:
            return 0
        light = -0.55 * dx - 0.6 * dy + 0.58 * math.sqrt(1 - d)
        return max(light, 0.13) ** 1.25
    return shade


def hash_mark(x, y):
    """Znak #_ z ikony RootLab."""
    sx = x + (y - 110) * 0.18
    bars = any(abs(sx - c) < 11 for c in (654, 712)) and 34 < y < 186
    rows = any(abs(y - c) < 11 for c in (84, 136)) and 618 < sx < 748
    under = 774 < x < 846 and 164 < y < 186
    return 0.95 - (y - 34) / 152 * 0.45 if bars or rows or under else 0.05


def play_mark(x, y):
    inside = 676 < x < 806 and abs(y - 110) < (806 - x) * 0.6
    return 0.95 - (x - 676) / 130 * 0.5 if inside else 0.05


def dark_card(h, body, label, style=""):
    t = THEMES["dark"]
    defs = ('<defs><linearGradient id="b" x2="1" y2="1"><stop stop-color="#17191d"/>'
            '<stop offset="1" stop-color="#08090b"/></linearGradient></defs>')
    frame = f'<rect x="0.5" y="0.5" width="{W - 1}" height="{h - 1}" rx="{RADIUS}" fill="url(#b)" stroke="{t["line"]}"/>'
    return svg(h, label, "\n".join([defs, frame] + body), style)


def banner():
    """Czarny baner, ten sam w obu motywach."""
    t, h, size, track, x = THEMES["dark"], 360, 122, -0.04, 48
    first, last = NAME.split()
    end = x + G900.width(last, size, track)
    body = [halftone(sphere(716, 180, 148), 562, 26, 872, 334),
            G900.path(first, size, x - 5, 142, t["strong"], tracking=track),
            G900.path(last, size, x - 5, 252, t["strong"], tracking=track),
            f'<rect class="cursor" x="{fmt(end + 8)}" y="168" width="32" height="84" fill="{t["strong"]}"/>',
            G300.path(TAGLINE, 29, x, 312, "#b4bac3")]
    style = (".cursor{animation:blink 1.1s steps(1) infinite}@keyframes blink{50%{opacity:0}}"
             "@media (prefers-reduced-motion:reduce){.cursor{animation:none}}")
    return dark_card(h, body, f"{NAME}. {TAGLINE}", style)


def cover(name, sub, mark):
    size = 84
    while G900.width(name, size, -0.035) > 540:
        size -= 1
    body = [halftone(mark, 600, 22, 872, 200),
            G900.path(name, size, 45, 118, "#f2f3f5", tracking=-0.035),
            G300.path(sub, 28, 48, 168, "#b4bac3")]
    return dark_card(220, body, f"{name}. {sub}")


def pill(t, icon, label, h=40, r=10, filled=False, quiet=False):
    size = 15
    d = re.search(r'<path d="([^"]+)"', (ICONS / f"{icon}.svg").read_text(encoding="utf-8")).group(1)
    w = round(14 + 18 + 9 + G600.width(label, size) + 16)
    fg = t["card"] if filled else t["strong"]
    bg = t["strong"] if filled else t["soft"] if quiet else t["card"]
    line = bg if filled or quiet else t["line"]
    body = [f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="{r}" fill="{bg}" stroke="{line}"/>',
            f'<path transform="translate(14 {h / 2 - 9}) scale(.75)" fill="{fg}" d="{d}"/>',
            G600.path(label, size, 41, h / 2 + 5.5, fg)]
    return svg(h, label, "\n".join(body), width=w)


def activity(t, days):
    counts = [c for _, c in days]
    total, active, peak = sum(counts), sum(1 for c in counts if c), max(counts, default=0)
    weeks = [days[max(i - 7, 0):i] for i in range(len(days), 0, -7)][::-1]
    sums = [sum(c for _, c in w) for w in weeks]
    top = max(sums, default=0) or 1
    h, left, right, base, amp = 400, 40, W - 40, 340, 160
    body = [card(h, t)]
    for i, (num, lab) in enumerate([(total, "kontrybucje w roku"), (peak, "w rekordowy dzień"), (active, "aktywne dni")]):
        x = left + i * 286
        body.append(G900.path(str(num), 64, x - 3, 82, t["strong"], tracking=-0.03))
        body.append(G300.path(lab, 25, x, 120, t["muted"]))
    step = (right - left) / len(weeks)
    bw, last = step * 0.62, -99
    for i, (week, n) in enumerate(zip(weeks, sums)):
        x = left + i * step
        bh = max(n / top * amp, 4)
        color = t["strong"] if n == top else t["bar"] if n else t["line"]
        body.append(f'<rect x="{fmt(x)}" y="{fmt(base - bh)}" width="{fmt(bw)}" height="{fmt(bh)}" rx="{fmt(min(bw, bh) / 2)}" fill="{color}"/>')
        first = next((d for d, _ in week if d.day == 1), None)
        if first and first.month % 2 == 0 and x - last > 90 and x < right - 40:
            body.append(MONO.path(MONTHS[first.month - 1], 22, x, base + 34, t["dim"]))
            last = x
    label = f"Ostatnie 365 dni na GitHubie: {total} kontrybucji, {peak} w rekordowy dzień, {active} aktywnych dni"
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
    write(out / "cover-rootlab.svg", cover("RootLab", "Pentesty i SOC na Twoim Macu", hash_mark))
    write(out / "cover-etycznyhacker.svg", cover("etycznyhacker.sh", "Cyberbezpieczeństwo po polsku", play_mark))
    for mode, t in THEMES.items():
        for icon, label in BUTTONS:
            write(out / f"btn-{icon}-{mode}.svg", pill(t, icon, label))
        for icon, label in PRIMARY:
            write(out / f"btn-{icon}-{mode}.svg", pill(t, icon, label, h=44, filled=True))
        for icon, label in TAGS:
            write(out / f"tag-{icon}-{mode}.svg", pill(t, icon, label, h=36, r=18, quiet=True))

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
