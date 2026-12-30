# -*- coding: utf-8 -*-
"""Render lesson text ("Markdown-lite") to a safe HTML fragment.

Supported, deliberately small:
  * blank line            -> new paragraph
  * ``- item`` / ``* item`` lines -> bulleted list
  * ``1. item`` lines     -> numbered list
  * ``**bold**``, ``*italic*``, `` `code` ``
  * ``{working_folder}``   -> the lesson's practice data folder (and other
    tokens supplied by the plugin)

All other text is HTML-escaped, so lesson files cannot inject HTML, links or
scripts. Pure Python: no QGIS imports.
"""

import html
import re

_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ITALIC = re.compile(r"(?<![\*\w])\*(?!\s)(.+?)(?<!\s)\*(?![\*\w])")
_CODE = re.compile(r"`([^`]+)`")
_BULLET = re.compile(r"^\s*[-*]\s+(.*)$")
_NUMBERED = re.compile(r"^\s*\d+[.)]\s+(.*)$")
_TOKEN = re.compile(r"\{([a-z_]+)\}")


def _inline(text, tokens):
    # Tokens are substituted before escaping so their values are escaped too;
    # unknown tokens are left as they are.
    text = _TOKEN.sub(lambda m: tokens.get(m.group(1), m.group(0)), text)
    text = html.escape(text, quote=True)
    parts = _CODE.split(text)  # odd indices are code spans
    out = []
    for i, part in enumerate(parts):
        if i % 2:
            out.append("<code>%s</code>" % part)
        else:
            part = _BOLD.sub(r"<b>\1</b>", part)
            part = _ITALIC.sub(r"<i>\1</i>", part)
            out.append(part)
    return "".join(out)


def render(text, tokens=None):
    tokens = dict(tokens or {})
    if not text:
        return ""
    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip())
    html_blocks = []
    for block in blocks:
        lines = [l for l in block.split("\n") if l.strip()]
        if lines and all(_BULLET.match(l) for l in lines):
            items = "".join("<li>%s</li>" % _inline(_BULLET.match(l).group(1), tokens)
                            for l in lines)
            html_blocks.append("<ul>%s</ul>" % items)
        elif lines and all(_NUMBERED.match(l) for l in lines):
            items = "".join("<li>%s</li>" % _inline(_NUMBERED.match(l).group(1), tokens)
                            for l in lines)
            html_blocks.append("<ol>%s</ol>" % items)
        else:
            html_blocks.append("<p>%s</p>" % "<br/>".join(_inline(l.strip(), tokens)
                                                       for l in lines))
    return "\n".join(html_blocks)
