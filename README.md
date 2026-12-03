<div align="center">

# KHost.Plugins.ProFootballThemes

[![KHost contracts 1.2.0](https://img.shields.io/badge/KHost-contracts%201.2.0-c8372d)](https://github.com/riddlemd/KHost)
[![Themes](https://img.shields.io/badge/themes-32-2f6f78)](#the-themes)
[![No code](https://img.shields.io/badge/code-none%2C%20themes%20only-lightgrey)](#how-it-works)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

</div>

---

Console themes for [KHost](https://github.com/riddlemd/KHost) in the colours of all 32 North American pro football teams.

> [!NOTE]
> This is an unofficial fan pack, not affiliated with or endorsed by any league or team. Team names are
> used only to say whose colours a theme carries, and no league name is used. No logos are included.

## The themes

One theme per team, named after it ("Green Bay Packers"), from Arizona to Washington. Each theme keeps a dark
console: the backgrounds take the team's darkest colour, buttons and the playing song take its main colour, and links
and badges take its second colour. The header carries faint yard lines.

Open [`docs/preview.html`](docs/preview.html) in a browser to see every theme before installing.

Every colour is lifted as far as it needs to be to read on the dark background, so some team colours look lighter
than on a jersey (a navy main colour becomes a brighter blue). The status colours (success, warning, danger) stay the
same in every theme, so a red button still means "careful" on a red team.

## Install

Needs KHost with plugin contracts **1.2.0** or later (the first to accept themes from plugins).

1. Unzip the [release](https://github.com/riddlemd/KHost.Plugins.ProFootballThemes/releases/latest) into its own folder under
   KHost's `plugins/` directory.
2. Enable **Pro Football Team Themes** on KHost's Plugins page and restart KHost.
3. Pick a team from the theme picker. On the Themes page each one is marked "Plugin: Pro Football Team Themes".

The themes are read-only, like the built-ins. To adjust one, use **Duplicate** on the Themes page and edit the copy.
Disabling or removing the plugin removes its themes; if one was in use, KHost goes back to its default theme.

## How it works

The plugin is content only: a `manifest.json` that lists the themes, and one stylesheet per team in `themes/`. There
is no `.dll`. KHost serves each stylesheet exactly as written, the same way as its built-in themes.

## Build from source

Requires Python 3 (standard library only).

```sh
python3 tools/build.py --zip          # src/themes/*.css, src/manifest.json, docs/preview.html, dist/*.zip
python3 -m unittest discover tests    # shape, every value set, contrast
```

The team colours live in [`tools/teams.json`](tools/teams.json): three per team (dark, primary, accent). Change a
colour there and rebuild; never edit the generated stylesheets. The tests check that:

- the manifest lists exactly the files in `themes/`, each with an id KHost accepts, under 256 KB, and prefixed `football-`
  so it can never clash with a KHost built-in;
- every theme sets every value a built-in theme sets (checked against a sibling KHost checkout when there is one);
- text, buttons and links meet WCAG contrast on their backgrounds (4.5:1 for words, 3:1 for buttons and selections);
- the committed files match what `build.py` writes.

Colours come from [nflverse](https://github.com/nflverse/nflverse-pbp)'s `teams_colors_logos.csv`, with current
official shades where a team's palette has changed since.

## License

[MIT](LICENSE) for the code and stylesheets. Team names and colours belong to their owners.
