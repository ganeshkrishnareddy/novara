from pathlib import Path
import re

WEB_DIR = Path(__file__).resolve().parents[1]
INLINE_STYLE_ATTR_RE = re.compile(r"""style\s*=\s*["']""", re.IGNORECASE)


def test_web_assets_have_no_inline_style_attributes() -> None:
    for filename in ("app.js", "index.html"):
        target = WEB_DIR / filename
        content = target.read_text(encoding="utf-8")
        matches = INLINE_STYLE_ATTR_RE.findall(content)
        assert not matches, f"{filename} contains inline style attributes: {matches}"
