#!/usr/bin/env python3
"""
Patch @zen-browser/surfer's windowsPathToUnix() on Windows so MSYS2 paths keep
their drive letter (e.g., D:\\a\\min-browser\\dist -> /d/a/min-browser/dist)
instead of stripping it (/a/min-browser/dist), which breaks make_full_update.sh.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_TARGET = ROOT / "node_modules" / "@zen-browser" / "surfer" / "dist" / "utils" / "fs.js"

# Matches compiled JS forms of:
#   (process.env.SURFER_SIGNING_MODE ? '/c' : '') + path.replace(/[\\]+/g, '/').replace(/^([a-zA-Z]+:|\.\/)/, '')
# including variations in quotes (single/double), whitespace, and optional parens/casts.
REPLACE_PATTERN = re.compile(
    r"""(?:\(\s*process\.env\.SURFER_SIGNING_MODE\s*\?\s*['"]/c['"]\s*:\s*['"]['"]\s*\)\s*\+\s*)?"""
    r"""(?P<var>\w+)\.replace\(\s*/\[\\\\\]\+/g\s*,\s*['"]/['"]\s*\)\s*"""
    r"""\.replace\(\s*/\^\(\[a-zA-Z\]\+:?\|\\\.\/\)/\s*,\s*['"]['"]\s*\)"""
)

MARKER = "replace(/^([a-zA-Z]):\\//, (_, d) => '/' + d.toLowerCase() + '/')"


def patch_content(text: str) -> tuple[str, str]:
    if MARKER in text:
        idx = text.find("windowsPathToUnix")
        snippet = text[max(0, idx - 20) : idx + 320] if idx != -1 else MARKER
        return text, f"already_patched\n{snippet}"

    match = REPLACE_PATTERN.search(text)
    if not match:
        # Fallback: match the broader windowsPathToUnix replace chain up to closing paren of second .replace(...)
        fallback = re.compile(
            r"""(windowsPathToUnix\s*=\s*\(\s*(?P<arg>\w+)\s*\)\s*=>\s*[^;]*?)"""
            r"""(?P<argref>\b\2\b\.replace\([^\n;]*?\)\.replace\([^\n;]*?['"]['"]\s*\))""",
            re.S,
        )
        fb_match = fallback.search(text)
        if not fb_match:
            idx = text.find("windowsPathToUnix")
            ctx = text[max(0, idx - 40) : idx + 400] if idx != -1 else "<windowsPathToUnix not found>"
            raise RuntimeError(f"Could not match windowsPathToUnix replace expression.\nContext:\n{ctx}")
        var = fb_match.group("arg")
        replacement = (
            f"{var}.replace(/[\\\\\\\\]+/g, '/')"
            f".replace(/^([a-zA-Z]):\\//, (_, d) => '/' + d.toLowerCase() + '/')"
            f".replace(/^\\.\\//, '')"
        )
        new_text = text[: fb_match.start("argref")] + replacement + text[fb_match.end("argref") :]
        # Strip SURFER_SIGNING_MODE '/c' prefix if it precedes the replaced expression
        prefix_re = re.compile(
            r"""\(\s*process\.env\.SURFER_SIGNING_MODE\s*\?\s*['"]/c['"]\s*:\s*['"]['"]\s*\)\s*\+\s*"""
            + re.escape(replacement)
        )
        new_text = prefix_re.sub(replacement, new_text, count=1)
        idx = new_text.find("windowsPathToUnix")
        snippet = new_text[max(0, idx - 20) : idx + 340]
        return new_text, f"patched_fallback\n{snippet}"

    var = match.group("var")
    replacement = (
        f"{var}.replace(/[\\\\\\\\]+/g, '/')"
        f".replace(/^([a-zA-Z]):\\//, (_, d) => '/' + d.toLowerCase() + '/')"
        f".replace(/^\\.\\//, '')"
    )
    new_text = text[: match.start()] + replacement + text[match.end() :]
    idx = new_text.find("windowsPathToUnix")
    snippet = new_text[max(0, idx - 20) : idx + 340] if idx != -1 else replacement
    return new_text, f"patched\n{snippet}"


def main() -> int:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_TARGET
    if not target.exists():
        print(f"[patch-surfer-win] ERROR: Target file not found: {target}", file=sys.stderr)
        return 1

    original = target.read_text(encoding="utf-8")
    updated, status_msg = patch_content(original)
    if updated != original:
        target.write_text(updated, encoding="utf-8")
    print(f"[patch-surfer-win] {target}: {status_msg}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
