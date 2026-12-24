[🇧🇷 Português](README.md) · 🇺🇸 English

# Pomar Dictionary

Definitions, synonyms and translations offline, plus Look Up (⌃⌘D) for the selected word in any app.

Part of **[Pomar OS](https://github.com/Pomar-OS/pomar-os)**, which brings the Mac way of working to any computer running Ubuntu 24.04, especially old Macs. Development happens in `pomar-os`; this repository is a copy synced on every release, for anyone who wants to study or reuse just this program. The interface is in Brazilian Portuguese (in Pomar OS this app is called **Dicionário**).

![Dictionary](https://raw.githubusercontent.com/Pomar-OS/pomar-os/main/docs/imagens/dicionario.webp)

## What it does

- Suggestions as you type, with accents and capitals handled as on a Mac
- All, Portuguese (synonyms), English, Portuguese–English and English–Portuguese tabs; extra dictd dictionaries under Others
- Free data from Ubuntu: WordNet, GCIDE (Webster 1913), FreeDict and the MyThes pt-BR thesaurus
- Look Up (⌃⌘D): a popover near the pointer with the definition and "Open in Dictionary", in ~0.1 s
- Wikipedia only if you turn it on in Settings and click its tab; off by default
- Back and forward (⌘[ ⌘]), text size (⌘+ ⌘−) and clickable words

## Shortcuts

| Shortcut | What it does |
|---|---|
| ⌃⌘D | look up the selected word |
| ⌘[ / ⌘] | back / forward |
| ⌘+ / ⌘− | text size |
| ⌘1…⌘7 | switch tab |
| ⌘, | settings |

## Use

The easiest way is to install the whole of Pomar OS: see the [install guide](https://github.com/Pomar-OS/pomar-os/blob/main/docs/INSTALL.en.md).

To study or run just this program on Ubuntu 24.04 with KDE Plasma 5, the code is in `src/` (with `src/comum/`, the library shared by the apps). Dependencies for each app are listed in step `75-macos.sh` of pomar-os.

The names shown on screen come from the brand package (`src/comum/marca.py`).

## Tests

The `teste_*.py` files run headless (`QT_QPA_PLATFORM=offscreen`) with fake data and services.

## License and authors

GPL-3.0. Created by **Alan Grossi** and **Claude** (Anthropic), 2026.

