# Guided-Lessions
Gamified training plugin for QGIS. This is a proof of concept for now with only a few lessons for now.

## Install

Download `guided_lessons-<version>.zip` from the [Releases](https://github.com/Wookiee2000/guided_lessons/releases) page, then in QGIS (3.44 or later) choose
**Plugins → Manage and Install Plugins → Install from ZIP**.

## Repository layout

- `guided_lessons/` — the plugin source. This folder is exactly what goes inside the release zip.
  See `guided_lessons/README.md` for user documentation and `guided_lessons/docs/` for the lesson format.

To build a release zip from the repository root:

```
zip -r guided_lessons-<version>.zip guided_lessons -x '*/__pycache__/*' '*.pyc'
```

Only load lesson files from sources you trust.
