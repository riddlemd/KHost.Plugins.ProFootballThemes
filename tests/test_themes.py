"""Checks the generated themes: the plugin's shape KHost requires, every value a theme needs, and readability.

    python3 -m unittest discover tests
"""

from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build  # noqa: E402

# KHost's rules for a plugin theme file (PluginLoader.ApplyThemes).
ID_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
MAX_BYTES = 256 * 1024

# Every value a KHost theme sets, as the built-in themes do (wwwroot/scss/themes/*.scss).
REQUIRED = """
--kh-primary --kh-primary-hover --kh-primary-bright --kh-primary-glow --kh-primary-subtle --kh-primary-dim
--kh-accent --kh-accent-hover --kh-accent-bright --kh-accent-glow --kh-bg --kh-button-primary-text
--kh-button-accent-text --kh-bg-card --kh-bg-card-dark --kh-bg-elevated --kh-bg-input --kh-border
--kh-border-bright --kh-text --kh-text-secondary --kh-text-muted --kh-success --kh-warning --kh-info --kh-danger
--kh-danger-glow --kh-radius --kh-radius-lg --kh-transition --kh-font --kh-font-display --bs-body-bg
--bs-body-color --bs-secondary-color --bs-tertiary-color --bs-card-bg --bs-card-border-color --bs-border-color
--bs-border-color-translucent --bs-link-color --bs-link-hover-color --bs-primary --bs-primary-rgb
--bs-table-hover-bg --bs-table-striped-bg --kh-bg-header --kh-logo-from --kh-logo-to --kh-card-header-bg
--kh-primary-active --kh-primary-glow-strong --kh-primary-bright-glow --kh-badge-info-bg --kh-badge-info-text
--kh-badge-info-border --kh-scrim --kh-track-bg --kh-table-stripe --kh-error-bg --kh-danger-bg-subtle
--kh-danger-bg-dim --kh-danger-border-subtle --kh-danger-bright --kh-warning-subtle --kh-warning-border-subtle
--kh-success-subtle --kh-success-border-subtle --kh-flag-regular
""".split()

# A sibling KHost checkout, when there is one, is the authority on which values a theme sets.
KHOST_BUILT_IN = ROOT.parent.parent / "KHost" / "main" / "src" / "KHost.UserInterface" / "wwwroot" / "css" / "themes" / "inkwell.css"


def values(css: str) -> dict[str, str]:
    return dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", css))


class ManifestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.manifest = json.loads((build.SRC / "manifest.json").read_text())
        self.data = build.load_data()
        self.teams = self.data["teams"]

    def test_has_a_theme_for_each_team_in_the_league(self) -> None:
        count = self.data["teamCount"]
        self.assertEqual(count, len(self.teams))
        self.assertEqual(count, len(self.manifest["themes"]))
        self.assertEqual(count, len({t["name"] for t in self.teams}))

    def test_is_content_only(self) -> None:
        self.assertNotIn("entryAssembly", self.manifest)
        self.assertNotIn("apiVersion", self.manifest)

    def test_each_theme_file_meets_khosts_rules(self) -> None:
        for theme in self.manifest["themes"]:
            path = build.SRC / theme["file"]
            with self.subTest(theme["name"]):
                self.assertTrue(path.is_file())
                self.assertEqual(".css", path.suffix)
                self.assertRegex(path.stem, ID_PATTERN)
                self.assertTrue(path.stem.startswith(self.data["prefix"] + "-"),
                                "the league prefix keeps ids clear of KHost's built-ins and the other packs")
                self.assertLess(path.stat().st_size, MAX_BYTES)

    def test_ships_no_stray_theme_files(self) -> None:
        declared = {Path(t["file"]).name for t in self.manifest["themes"]}
        self.assertEqual(declared, {p.name for p in build.THEMES.glob("*")})


class ThemeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.teams = build.load_teams()

    def test_generated_files_are_current(self) -> None:
        for team in self.teams:
            with self.subTest(team["name"]):
                expected = build.stylesheet(team, build.palette(team))
                self.assertEqual(expected, (build.THEMES / f"{team['id']}.css").read_text(),
                                 "run python3 tools/build.py")
        self.assertEqual(build.manifest(self.teams), json.loads((build.SRC / "manifest.json").read_text()))

    def test_every_theme_sets_every_value(self) -> None:
        required = set(REQUIRED)
        if KHOST_BUILT_IN.is_file():
            required |= set(values(KHOST_BUILT_IN.read_text()))
        for team in self.teams:
            with self.subTest(team["name"]):
                missing = required - set(values((build.THEMES / f"{team['id']}.css").read_text()))
                self.assertEqual(set(), missing)

    def test_lifting_keeps_each_teams_hues(self) -> None:
        """A colour lightened to read on the dark console keeps the hue fans know: royal blue stays blue, red
        stays red (lightening in HSL turned the blue-and-red teams purple)."""
        for team in self.teams:
            p = build.palette(team)
            for role in ("primary", "accent"):
                source, lifted = build.oklch(team[role]), build.oklch(p[role])
                if source[1] < 0.04 or lifted[1] < 0.04:
                    continue  # greys, black and white have no hue to keep
                drift = abs((source[2] - lifted[2] + 180) % 360 - 180)
                with self.subTest(team["name"], role=role):
                    self.assertLess(drift, 6, f"{team[role]} became {p[role]}")

    def test_borders_are_neutral(self) -> None:
        for team in self.teams:
            css = (build.THEMES / f"{team['id']}.css").read_text()
            accent = build.rgba(build.palette(team)["accent"], 0.28)
            with self.subTest(team["name"]):
                self.assertNotIn(f"--kh-border: {accent}", css)

    def test_every_theme_is_readable(self) -> None:
        c = build.contrast
        for team in self.teams:
            p = build.palette(team)
            with self.subTest(team["name"]):
                self.assertGreaterEqual(c(p["text"], p["card"]), 12)
                self.assertGreaterEqual(c(p["text_secondary"], p["card"]), 7)
                self.assertGreaterEqual(c(p["text_muted"], p["card"]), build.MUTED_ON_CARD)
                self.assertGreaterEqual(c(p["primary"], p["card"]), build.PRIMARY_ON_CARD)
                self.assertGreaterEqual(c(p["accent"], p["card"]), build.ACCENT_ON_CARD)
                self.assertGreaterEqual(c(p["primary_bright"], p["bg"]), build.BRIGHT_ON_BG)
                self.assertGreaterEqual(c(p["accent_bright"], p["bg"]), build.BRIGHT_ON_BG)
                self.assertGreaterEqual(c(p["button_primary_text"], p["primary"]), build.BUTTON_TEXT)
                self.assertGreaterEqual(c(p["button_accent_text"], p["accent"]), build.BUTTON_TEXT)


if __name__ == "__main__":
    unittest.main()
