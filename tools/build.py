#!/usr/bin/env python3
"""Builds a league's team themes from tools/teams.json (the plugin's details and three colours per team).

The same script builds the pro football, basketball and baseball packs; only teams.json differs. Each team gives three colours (dark, primary, accent). Everything else a KHost theme needs is worked out from
those, the way the built-in themes are laid out, with each colour lifted until it reads on the dark background:

    python3 tools/build.py            # write src/themes/*.css, src/manifest.json and docs/preview.html
    python3 tools/build.py --zip      # ...and dist/<repo>-<version>.zip, the release payload

Standard library only. The generated files are committed, so a plugin build needs no Python.
"""

from __future__ import annotations

import colorsys
import json
import math
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
THEMES = SRC / "themes"

SCHEMA = "https://raw.githubusercontent.com/riddlemd/KHost/main/src/KHost.Abstractions/Models/Plugins/manifest.schema.json"

# Readability floors (WCAG contrast ratios) every theme is held to; tests/test_themes.py checks them again.
PRIMARY_ON_CARD = 3.0      # a button or selection against the card it sits on
ACCENT_ON_CARD = 4.5       # accent is used for text (links, badges)
BRIGHT_ON_BG = 7.0         # the bright variants are text on the darkest background
MUTED_ON_CARD = 4.5        # the faintest body text
BUTTON_TEXT = 4.5          # words on a primary/accent button

# Status colours stay the same in every team, so "danger" still means careful on a red team.
SUCCESS, WARNING, INFO, DANGER, DANGER_BRIGHT, FLAG = "#7FB069", "#F0B85C", "#6FA8DC", "#E0483C", "#F07A6E", "#E2645A"


# --- colour helpers ---------------------------------------------------------------------------------------------

def rgb(hex_: str) -> tuple[float, float, float]:
    h = hex_.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]


def hex_(c: tuple[float, float, float]) -> str:
    return "#" + "".join(f"{round(max(0.0, min(1.0, v)) * 255):02X}" for v in c)


def hls(hex_value: str) -> tuple[float, float, float]:
    return colorsys.rgb_to_hls(*rgb(hex_value))


def from_hls(h: float, l: float, s: float) -> str:
    return hex_(colorsys.hls_to_rgb(h, max(0.0, min(1.0, l)), max(0.0, min(1.0, s))))


def luminance(hex_value: str) -> float:
    def channel(v: float) -> float:
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(v) for v in rgb(hex_value))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# Colours are lightened in OKLCH, a space built to match how people see colour: changing its lightness
# keeps the hue and saturation a person perceives. Lightening in HSL instead drifts a royal blue to periwinkle
# and a red to pink, which turned the blue-and-red teams purple.

def _to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _from_linear(c: float) -> float:
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def oklch(colour: str) -> tuple[float, float, float]:
    """(lightness 0..1, chroma, hue in degrees) of a hex colour."""
    r, g, b = (_to_linear(v) for v in rgb(colour))
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    lightness = 0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s
    a = 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s
    b2 = 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s
    return lightness, math.hypot(a, b2), math.degrees(math.atan2(b2, a)) % 360


def from_oklch(lightness: float, chroma: float, hue: float) -> str:
    """The hex colour for an OKLCH value, giving up chroma (never hue) where the screen cannot show it."""
    lightness = max(0.0, min(1.0, lightness))
    while True:
        a, b = chroma * math.cos(math.radians(hue)), chroma * math.sin(math.radians(hue))
        l = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3
        m = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3
        s = (lightness - 0.0894841775 * a - 1.2914855480 * b) ** 3
        linear = (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
                  -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
                  -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)
        if chroma <= 0 or all(-1e-4 <= v <= 1 + 1e-4 for v in linear):
            return hex_(tuple(_from_linear(max(0.0, min(1.0, v))) for v in linear))
        chroma = max(0.0, chroma - 0.002)


def lift(colour: str, against: str, target: float) -> str:
    """Raise a colour's lightness, keeping its hue, until it reaches `target` contrast with `against`."""
    lightness, chroma, hue = oklch(colour)
    lifted = colour
    while contrast(lifted, against) < target and lightness < 1.0:
        lightness = min(1.0, lightness + 0.005)
        lifted = from_oklch(lightness, chroma, hue)
    return lifted


def settle(colour: str, card: str, floor: float, light: str, dark: str) -> str:
    """The lightness nearest the team's own that reads on the card (`floor`) and carries button words.

    A mid-tone (a bright red, a powder blue) fits neither white nor dark words at 4.5:1, so it is moved the
    shortest way up or down until one of them fits."""
    lightness, chroma, hue = oklch(colour)

    def fits(candidate: str) -> bool:
        return contrast(candidate, card) >= floor and max(contrast(light, candidate), contrast(dark, candidate)) >= BUTTON_TEXT

    for step in range(201):
        for l in (lightness + step / 200, lightness - step / 200):
            if 0.0 <= l <= 1.0 and fits(candidate := from_oklch(l, chroma, hue)):
                return candidate
    raise ValueError(f"no lightness of {colour} fits")


def shift(colour: str, by: float) -> str:
    lightness, chroma, hue = oklch(colour)
    return from_oklch(lightness + by, chroma, hue)


def rgba(colour: str, alpha: float) -> str:
    r, g, b = (round(v * 255) for v in rgb(colour))
    return f"rgba({r}, {g}, {b}, {alpha:g})"


def rgb_triplet(colour: str) -> str:
    return ", ".join(str(round(v * 255)) for v in rgb(colour))


def is_neutral(colour: str) -> bool:
    _, l, s = hls(colour)
    return s < 0.15 or l < 0.06


# --- one theme --------------------------------------------------------------------------------------------------

def palette(team: dict) -> dict[str, str]:
    # Backgrounds take the team's dark colour's hue; a black team borrows its primary's hue, faintly.
    tint = team["primary"] if is_neutral(team["dark"]) else team["dark"]
    h, _, s = hls(tint)
    s = min(s, 0.5) if not is_neutral(team["dark"]) else min(s, 0.25)
    bg, card, card_dark = from_hls(h, 0.07, s), from_hls(h, 0.11, s), from_hls(h, 0.095, s)
    elevated, input_ = from_hls(h, 0.155, s), from_hls(h, 0.05, s)

    text = from_hls(h, 0.94, min(s, 0.3))
    text_secondary = from_hls(h, 0.80, min(s, 0.2))
    text_muted = lift(from_hls(h, 0.62, min(s, 0.15)), card, MUTED_ON_CARD)

    primary = settle(lift(team["primary"], card, PRIMARY_ON_CARD), card, PRIMARY_ON_CARD, text, bg)
    accent = settle(lift(team["accent"], card, ACCENT_ON_CARD), card, ACCENT_ON_CARD, text, bg)
    if contrast(primary, accent) < 1.4:
        # Two blues or two greys: push the accent towards the light end so the two still tell apart.
        accent = settle(lift(accent, primary, 1.6), card, ACCENT_ON_CARD, text, bg)

    def button_text(on: str) -> str:
        return text if contrast(text, on) >= contrast(bg, on) else bg

    return {
        "bg": bg, "card": card, "card_dark": card_dark, "elevated": elevated, "input": input_,
        "text": text, "text_secondary": text_secondary, "text_muted": text_muted,
        "primary": primary, "primary_hover": shift(primary, 0.07), "primary_bright": lift(shift(primary, 0.15), bg, BRIGHT_ON_BG),
        "accent": accent, "accent_hover": shift(accent, -0.06), "accent_bright": lift(shift(accent, 0.1), bg, BRIGHT_ON_BG),
        "button_primary_text": button_text(primary), "button_accent_text": button_text(accent),
    }


def stylesheet(team: dict, p: dict[str, str]) -> str:
    yard_lines = "repeating-linear-gradient(90deg, rgba(255, 255, 255, 0.035) 0 2px, transparent 2px 48px)"
    return f"""/* {team['name']}: generated by tools/build.py from tools/teams.json. Edit those, not this file. */
:root {{
  --kh-primary: {p['primary']};
  --kh-primary-hover: {p['primary_hover']};
  --kh-primary-bright: {p['primary_bright']};
  --kh-primary-glow: {rgba(p['primary'], 0.45)};
  --kh-primary-subtle: {rgba(p['primary'], 0.14)};
  --kh-primary-dim: {rgba(p['primary'], 0.08)};
  --kh-accent: {p['accent']};
  --kh-accent-hover: {p['accent_hover']};
  --kh-accent-bright: {p['accent_bright']};
  --kh-accent-glow: {rgba(p['accent'], 0.45)};
  --kh-bg: {p['bg']};
  --kh-button-primary-text: {p['button_primary_text']};
  --kh-button-accent-text: {p['button_accent_text']};
  --kh-bg-card: {p['card']};
  --kh-bg-card-dark: {p['card_dark']};
  --kh-bg-elevated: {p['elevated']};
  --kh-bg-input: {p['input']};
  --kh-border: {rgba(p['text_secondary'], 0.22)};
  --kh-border-bright: {rgba(p['text_secondary'], 0.45)};
  --kh-text: {p['text']};
  --kh-text-secondary: {p['text_secondary']};
  --kh-text-muted: {p['text_muted']};
  --kh-success: {SUCCESS};
  --kh-warning: {WARNING};
  --kh-info: {INFO};
  --kh-danger: {DANGER};
  --kh-danger-glow: {rgba(DANGER, 0.3)};
  --kh-radius: 8px;
  --kh-radius-lg: 12px;
  --kh-transition: 0.15s ease;
  --kh-font: 'Segoe UI', sans-serif;
  --kh-font-display: 'Segoe UI Black', 'Arial Black', 'Segoe UI', sans-serif;
  --bs-body-bg: var(--kh-bg);
  --bs-body-color: var(--kh-text);
  --bs-secondary-color: var(--kh-text-secondary);
  --bs-tertiary-color: var(--kh-text-muted);
  --bs-card-bg: var(--kh-bg-card);
  --bs-card-border-color: var(--kh-border);
  --bs-border-color: var(--kh-border);
  --bs-border-color-translucent: var(--kh-border);
  --bs-link-color: var(--kh-accent-bright);
  --bs-link-hover-color: {shift(p['accent_bright'], 0.08)};
  --bs-primary: var(--kh-primary);
  --bs-primary-rgb: {rgb_triplet(p['primary'])};
  --bs-table-hover-bg: var(--kh-primary-subtle);
  --bs-table-striped-bg: var(--kh-primary-dim);
  --kh-bg-header: {yard_lines}, linear-gradient(180deg, {p['elevated']} 0%, {p['card']} 100%);
  --kh-logo-from: {p['primary']};
  --kh-logo-to: {p['accent']};
  --kh-card-header-bg: {rgba(p['primary'], 0.1)};
  --kh-primary-active: {rgba(p['primary'], 0.3)};
  --kh-primary-glow-strong: {rgba(p['primary'], 0.7)};
  --kh-primary-bright-glow: {rgba(p['primary_bright'], 0.7)};
  --kh-badge-info-bg: {rgba(p['accent'], 0.2)};
  --kh-badge-info-text: {p['accent_bright']};
  --kh-badge-info-border: {rgba(p['accent'], 0.4)};
  --kh-scrim: {rgba(p['input'], 0.72)};
  --kh-track-bg: {rgba(p['text'], 0.1)};
  --kh-table-stripe: rgba(0, 0, 0, 0.18);
  --kh-error-bg: linear-gradient(135deg, #3A1410, #24120D);
  --kh-danger-bg-subtle: {rgba(DANGER, 0.1)};
  --kh-danger-bg-dim: {rgba(DANGER, 0.2)};
  --kh-danger-border-subtle: {rgba(DANGER, 0.35)};
  --kh-danger-bright: {DANGER_BRIGHT};
  --kh-warning-subtle: {rgba(WARNING, 0.1)};
  --kh-warning-border-subtle: {rgba(WARNING, 0.3)};
  --kh-success-subtle: {rgba(SUCCESS, 0.1)};
  --kh-success-border-subtle: {rgba(SUCCESS, 0.25)};
  --kh-flag-regular: {FLAG};
}}
"""


# --- outputs ----------------------------------------------------------------------------------------------------

def load_data() -> dict:
    return json.loads((ROOT / "tools" / "teams.json").read_text())


def load_teams() -> list[dict]:
    return load_data()["teams"]


def manifest(teams: list[dict]) -> dict:
    return {"$schema": SCHEMA, **load_data()["plugin"],
            "themes": [{"name": t["name"], "file": f"themes/{t['id']}.css"} for t in teams]}


def preview(teams: list[dict], sheets: dict[str, str]) -> str:
    title = load_data()["plugin"]["name"]
    """A static page with a small console card per team, each painted by that team's own :root block."""
    scoped = "\n".join(sheets[t["id"]].split("\n", 1)[1].replace(":root", f".t-{t['id']}") for t in teams)
    cards = "\n".join(f"""<div class="t-{t['id']} card">
  <div class="hdr"><span class="logo">KHost</span><span class="tn">{t['name']}</span></div>
  <div class="body">
    <div class="row on"><span>▶ Sweet Caroline</span><span class="badge">3 tonight</span></div>
    <div class="row"><span>Mr. Brightside</span><span class="muted">⏱ 8 min</span></div>
    <div class="row"><span>Livin' on a Prayer</span><span class="muted">⏱ 12 min</span></div>
    <div class="btns"><button class="p">Play</button><button class="a">Announce</button><a href="#">Edit</a><button class="d">Stop</button></div>
  </div>
</div>""" for t in teams)
    return f"""<!doctype html>
<!-- Generated by tools/build.py: a look at every theme without installing the plugin. -->
<html lang="en"><head><meta charset="utf-8"><title>{title} for KHost</title>
<style>
body {{ margin: 24px; background: #111; color: #eee; font-family: 'Segoe UI', system-ui, sans-serif; }}
h1 {{ font-size: 20px; }} .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 16px; }}
.card {{ background: var(--kh-bg); border: 1px solid var(--kh-border); border-radius: var(--kh-radius-lg); overflow: hidden; color: var(--kh-text); font-family: var(--kh-font); }}
.hdr {{ background: var(--kh-bg-header); padding: 10px 12px; display: flex; gap: 10px; align-items: baseline; border-bottom: 1px solid var(--kh-border); }}
.logo {{ font-family: var(--kh-font-display); font-weight: 900; background: linear-gradient(90deg, var(--kh-logo-from), var(--kh-logo-to)); -webkit-background-clip: text; background-clip: text; color: transparent; }}
.tn {{ font-size: 13px; color: var(--kh-text-secondary); }}
.body {{ background: var(--kh-bg-card); padding: 8px; }}
.row {{ display: flex; justify-content: space-between; padding: 6px 8px; border-radius: var(--kh-radius); font-size: 13px; }}
.row.on {{ background: var(--kh-primary-active); color: var(--kh-primary-bright); }}
.muted {{ color: var(--kh-text-muted); }}
.badge {{ background: var(--kh-badge-info-bg); color: var(--kh-badge-info-text); border: 1px solid var(--kh-badge-info-border); border-radius: 999px; padding: 0 8px; font-size: 11px; }}
.btns {{ display: flex; gap: 6px; align-items: center; padding: 8px 4px 2px; }}
button {{ border: 0; border-radius: var(--kh-radius); padding: 5px 10px; font-size: 12px; font-weight: 600; }}
.p {{ background: var(--kh-primary); color: var(--kh-button-primary-text); }}
.a {{ background: var(--kh-accent); color: var(--kh-button-accent-text); }}
.d {{ background: var(--kh-danger-bg-dim); color: var(--kh-danger-bright); border: 1px solid var(--kh-danger-border-subtle); }}
a {{ color: var(--bs-link-color); font-size: 12px; }}
{scoped}
</style></head><body>
<h1>{title} for KHost: {len(teams)} themes</h1>
<div class="grid">
{cards}
</div></body></html>
"""


def build(make_zip: bool) -> None:
    teams = load_teams()
    THEMES.mkdir(parents=True, exist_ok=True)
    sheets = {t["id"]: stylesheet(t, palette(t)) for t in teams}

    for stale in THEMES.glob("*.css"):
        if stale.stem not in sheets:
            stale.unlink()
    for team_id, css in sheets.items():
        (THEMES / f"{team_id}.css").write_text(css)

    (SRC / "manifest.json").write_text(json.dumps(manifest(teams), indent=2) + "\n")
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "preview.html").write_text(preview(teams, sheets))
    print(f"Wrote {len(sheets)} themes, src/manifest.json and docs/preview.html")

    if make_zip:
        dist = ROOT / "dist"
        dist.mkdir(exist_ok=True)
        target = dist / f"{ROOT.parent.name}-{load_data()['plugin']['version']}.zip"
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(SRC / "manifest.json", "manifest.json")
            for css in sorted(THEMES.glob("*.css")):
                z.write(css, f"themes/{css.name}")
        print(f"Wrote {target.relative_to(ROOT)}")


if __name__ == "__main__":
    build(make_zip="--zip" in sys.argv[1:])
