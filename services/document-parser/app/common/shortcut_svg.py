"""Server-side validation for user-supplied inline shortcut SVG icons."""

from __future__ import annotations

import html
import re
from xml.etree import ElementTree

_ALLOWED_TAGS = frozenset({
    "svg", "g", "path", "circle", "ellipse", "rect", "line", "polyline",
    "polygon", "defs", "lineargradient", "radialgradient", "stop", "title",
    "desc", "clippath", "mask", "pattern", "use", "symbol", "text", "tspan",
})
_DANGEROUS_MARKUP = re.compile(
    r"<(!doctype|!entity|script|foreignobject|iframe|embed|object|animate|set)\b"
    r"|javascript:|vbscript:|data:|expression\s*\(|@import",
    re.I,
)


def validate_shortcut_svg(value: str, *, allow_empty: bool = True) -> str:
    """Reject markup that can execute script after HTML entity decoding."""
    value = (value or "").strip()
    if not value:
        if allow_empty:
            return value
        raise ValueError("invalid_shortcut_icon_svg")
    if not value.startswith("<svg"):
        raise ValueError("invalid_shortcut_icon_svg")
    decoded = value
    for _ in range(5):
        next_decoded = html.unescape(decoded)
        if next_decoded == decoded:
            break
        decoded = next_decoded
    if _DANGEROUS_MARKUP.search(decoded):
        raise ValueError("invalid_shortcut_icon_svg")
    try:
        root = ElementTree.fromstring(decoded)
    except ElementTree.ParseError as exc:
        raise ValueError("invalid_shortcut_icon_svg") from exc
    for element in root.iter():
        tag = element.tag.rsplit("}", 1)[-1].lower()
        if tag not in _ALLOWED_TAGS:
            raise ValueError("invalid_shortcut_icon_svg")
        for name, raw in element.attrib.items():
            attr = name.rsplit("}", 1)[-1].lower()
            attr_value = str(raw or "").strip().lower()
            if attr.startswith("on"):
                raise ValueError("invalid_shortcut_icon_svg")
            if attr in {"href", "xlink:href"} and not attr_value.startswith("#"):
                raise ValueError("invalid_shortcut_icon_svg")
            if "javascript:" in attr_value or "vbscript:" in attr_value:
                raise ValueError("invalid_shortcut_icon_svg")
            if "url(" in attr_value and "url(#" not in attr_value:
                raise ValueError("invalid_shortcut_icon_svg")
    return value
