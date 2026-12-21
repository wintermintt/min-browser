#!/usr/bin/env python3
"""
Min Browser — Idempotent Zero-Conflict Fork Applier

Re-applies all Min Browser customizations cleanly on top of upstream Zen Browser:
  1. surfer.json                 (branding identity & GitHub repo, preserving upstream Firefox/Zen versions)
  2. configs/common/mozconfig    (Min basename, distribution-id, repo URL, minimal build flags)
  3. prefs/**/*.yaml             (surgical updates to existing upstream prefs + zzz-min-minimal.yaml)
  4. src/zen/common/*            (installs min-minimal.css & MinMinimal.mjs with 1-line guarded hooks)
  5. configs/branding/release/*  (optional via --branding)

Usage:
  python fork/apply.py
  python fork/apply.py --branding
  python fork/apply.py --check
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORK_DIR = ROOT / "fork"
BRAND_JSON = FORK_DIR / "brand.json"
PREFS_OVERRIDES_YAML = FORK_DIR / "prefs" / "min-overrides.yaml"

HOOK_CSS = "%include min-minimal.css"
HOOK_JAR_JS = "        content/browser/MinMinimal.mjs                                          (../../zen/common/modules/MinMinimal.mjs)"
HOOK_JAR_CSS = "        content/browser/zen-styles/min-minimal.css                              (../../zen/common/styles/min-minimal.css)"
HOOK_PRELOAD = '    "chrome://browser/content/MinMinimal.mjs",'
HOOK_SETTINGS_JAR = "        content/browser/zen-components/windows/settings/MinUnifiedSettings.mjs                  (../../zen/settings/MinUnifiedSettings.mjs)"
HOOK_SETTINGS_SCRIPT = '  <html:script type="module" src="chrome://browser/content/zen-components/windows/settings/MinUnifiedSettings.mjs"/>'

MOZCONFIG_BEGIN = "# >>> MIN-FORK-OPTIONS >>>"
MOZCONFIG_END = "# <<< MIN-FORK-OPTIONS <<<"
CSS_BLOCK_BEGIN = "/* >>> MIN-FORK-CSS >>> */"
CSS_BLOCK_END = "/* <<< MIN-FORK-CSS <<< */"


def load_yaml_file(path: Path) -> dict:
    try:
        import yaml  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "PyYAML is required to run fork/apply.py. Install it with: pip install pyyaml"
        ) from exc
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def format_yaml_scalar(val) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (int, float)):
        return str(val)
    s = str(val)
    # Preserve pre-quoted strings (e.g. '"none"') or quote plain strings safely
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return s
    return s


def apply_surfer_json(brand: dict, check_only: bool) -> list[str]:
    issues: list[str] = []
    surfer_path = ROOT / "surfer.json"
    data = json.loads(surfer_path.read_text(encoding="utf-8"))

    desired_top = {
        "name": brand["name"],
        "vendor": brand["vendor"],
        "appId": brand["appId"],
        "binaryName": brand["binaryName"],
        "updateHostname": brand["updateHostname"],
    }

    changed = False
    for k, v in desired_top.items():
        if data.get(k) != v:
            changed = True
            if check_only:
                issues.append(f"surfer.json: {k} is {data.get(k)!r}, expected {v!r}")
            else:
                data[k] = v

    brands = data.get("brands", {})
    if "release" in brands:
        rel = brands["release"]
        rel_updates = {
            "backgroundColor": brand["backgroundColor"],
            "brandShorterName": brand["shorterName"],
            "brandShortName": brand["shortName"],
            "brandFullName": brand["name"],
        }
        for k, v in rel_updates.items():
            if rel.get(k) != v:
                changed = True
                if check_only:
                    issues.append(f"surfer.json: brands.release.{k} mismatch")
                else:
                    rel[k] = v
        if rel.get("release", {}).get("github", {}).get("repo") != brand["repo"]:
            changed = True
            if check_only:
                issues.append("surfer.json: brands.release.release.github.repo mismatch")
            else:
                rel.setdefault("release", {}).setdefault("github", {})["repo"] = brand["repo"]

    if "twilight" in brands:
        twi = brands["twilight"]
        twi_updates = {
            "backgroundColor": brand["backgroundColor"],
            "brandShorterName": brand["shorterName"],
            "brandShortName": f"{brand['shortName']} Dev",
            "brandFullName": f"{brand['name']} Dev",
        }
        for k, v in twi_updates.items():
            if twi.get(k) != v:
                changed = True
                if not check_only:
                    twi[k] = v
        if twi.get("release", {}).get("github", {}).get("repo") != brand["repo"]:
            changed = True
            if not check_only:
                twi.setdefault("release", {}).setdefault("github", {})["repo"] = brand["repo"]

    if changed and not check_only:
        surfer_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print("[apply] Updated surfer.json")
    elif not check_only:
        print("[apply] surfer.json already up to date")
    return issues


def apply_mozconfig(brand: dict, check_only: bool) -> list[str]:
    issues: list[str] = []
    moz_path = ROOT / "configs" / "common" / "mozconfig"
    original = moz_path.read_text(encoding="utf-8")
    text = original

    replacements = [
        (r"(ac_add_options --with-app-basename=).+", rf"\g<1>{brand['appBasename']}"),
        (r"(export MOZ_APP_BASENAME=).+", rf"\g<1>{brand['appBasename']}"),
        (r"(ac_add_options --with-distribution-id=).+", rf"\g<1>{brand['distributionId']}"),
        (r"(export MOZ_SOURCE_REPO=).+", rf"\g<1>{brand['sourceRepoUrl']}"),
    ]
    for pattern, repl in replacements:
        new_text, count = re.subn(pattern, repl, text)
        if count == 0:
            issues.append(f"configs/common/mozconfig: anchor not found: {pattern}")
        text = new_text

    min_block = "\n".join(
        [
            MOZCONFIG_BEGIN,
            "# Min Browser lightweight build flags (strip background bloat services)",
            "ac_add_options --disable-crashreporter",
            "ac_add_options --disable-parental-controls",
            "ac_add_options --disable-maintenance-service",
            MOZCONFIG_END,
        ]
    )

    if MOZCONFIG_BEGIN in text and MOZCONFIG_END in text:
        text = re.sub(
            rf"{re.escape(MOZCONFIG_BEGIN)}.*?{re.escape(MOZCONFIG_END)}",
            min_block,
            text,
            flags=re.S,
        )
    else:
        text = text.rstrip() + "\n\n" + min_block + "\n"

    if text != original:
        if check_only:
            issues.append("configs/common/mozconfig needs update")
        else:
            moz_path.write_text(text, encoding="utf-8")
            print("[apply] Updated configs/common/mozconfig")
    elif not check_only:
        print("[apply] configs/common/mozconfig already up to date")
    return issues


def apply_prefs(check_only: bool) -> list[str]:
    issues: list[str] = []
    spec = load_yaml_file(PREFS_OVERRIDES_YAML)
    overrides: dict = spec.get("overrides", {}) or {}
    additions: list[dict] = spec.get("additions", []) or []

    prefs_root = ROOT / "prefs"
    generated_file = prefs_root / "zen" / "zzz-min-minimal.yaml"

    # Scan all upstream YAML files (excluding our generated file)
    upstream_files = sorted(
        p for p in prefs_root.rglob("*.yaml") if p.resolve() != generated_file.resolve()
    )

    found_overrides: set[str] = set()
    existing_pref_names: set[str] = set()

    for yf in upstream_files:
        content = yf.read_text(encoding="utf-8")
        for m in re.finditer(r"^- name:\s*([^\s#]+)", content, flags=re.M):
            existing_pref_names.add(m.group(1).strip())

        updated = content
        for pref_name, desired_val in overrides.items():
            # Match a pref block starting with `- name: <pref_name>` and update its `value:` line
            # while preserving whitespace before inline `#` comments AND supporting quoted `#hex` values.
            block_re = re.compile(
                rf'(^- name:\s*{re.escape(pref_name)}\s*\n(?:(?!^- name:).*?\n)*?^\s+value:\s*)("[^"]*"|\'[^\']*\'|[^\n#]*?)(?=[ \t]*(?:#|\r?\n|$))((?:(?!^- name:).*?\n)*)',
                flags=re.M,
            )
            val_str = format_yaml_scalar(desired_val)

            def _repl(match: re.Match) -> str:
                found_overrides.add(pref_name)
                prefix, old_val, suffix = match.group(1), match.group(2).strip(), match.group(3)
                # Ensure a space separates the value from any immediately following inline `#` comment
                if suffix.startswith("#"):
                    suffix = " " + suffix
                # If upstream tied value to "@cond", strip its `condition:` line so our explicit value applies unconditionally
                if old_val in ('"@cond"', "'@cond'", "@cond"):
                    suffix = re.sub(r"^\s+condition:.*\n?", "", suffix, flags=re.M)
                return f"{prefix}{val_str}{suffix}"

            updated = block_re.sub(_repl, updated)

        if updated != content:
            if check_only:
                issues.append(f"{yf.relative_to(ROOT)} needs pref override updates")
            else:
                yf.write_text(updated, encoding="utf-8")
                print(f"[apply] Updated prefs in {yf.relative_to(ROOT)}")

    # Any override whose pref no longer exists upstream falls back cleanly into zzz-min-minimal.yaml
    extra_entries: list[dict] = []
    for pref_name, desired_val in overrides.items():
        if pref_name not in found_overrides:
            extra_entries.append({"name": pref_name, "value": desired_val})

    # Avoid duplicating any pref that upstream added later
    final_additions: list[dict] = []
    for item in extra_entries + additions:
        name = item["name"]
        if name in existing_pref_names:
            # Update it in-place if upstream started defining it
            continue
        final_additions.append(item)

    lines = [
        "# This Source Code Form is subject to the terms of the Mozilla Public",
        "# License, v. 2.0. If a copy of the MPL was not distributed with this",
        "# file, You can obtain one at http://mozilla.org/MPL/2.0/.",
        "#",
        "# AUTO-GENERATED by `python fork/apply.py` from `fork/prefs/min-overrides.yaml`.",
        "# Do not edit manually; edit `fork/prefs/min-overrides.yaml` and re-run `fork/apply.py`.",
        "",
    ]
    for item in final_additions:
        lines.append(f"- name: {item['name']}")
        lines.append(f"  value: {format_yaml_scalar(item['value'])}")
        if item.get("locked"):
            lines.append("  locked: true")
        if item.get("sticky"):
            lines.append("  sticky: true")
        lines.append("")

    generated_text = "\n".join(lines).rstrip() + "\n"
    if not generated_file.exists() or generated_file.read_text(encoding="utf-8") != generated_text:
        if check_only:
            issues.append(f"{generated_file.relative_to(ROOT)} is missing or out of date")
        else:
            generated_file.write_text(generated_text, encoding="utf-8")
            print(f"[apply] Wrote {generated_file.relative_to(ROOT)}")
    elif not check_only:
        print(f"[apply] {generated_file.relative_to(ROOT)} already up to date")

    # Verify no glued inline comments (`value: 0# comment`) and verify parsed YAML types match overrides
    def _expected_type(v):
        if isinstance(v, bool):
            return bool
        if isinstance(v, int):
            return int
        if isinstance(v, float):
            return float
        if isinstance(v, str):
            return str
        return type(v)

    all_yaml_files = sorted(prefs_root.rglob("*.yaml"))
    for yf in all_yaml_files:
        raw_text = yf.read_text(encoding="utf-8")
        for line_no, line in enumerate(raw_text.splitlines(), 1):
            # Ignore `#` inside quoted hex color strings like `value: "#4d7c3f"`
            if re.search(r'^\s+value:\s*(?:"[^"]*"|\'[^\']*\')\s*#', line):
                if not re.search(r'^\s+value:\s*(?:"[^"]*"|\'[^\']*\')[ \t]+#', line):
                    issues.append(
                        f"{yf.relative_to(ROOT)}:{line_no}: glued '#' comment on value line: {line.strip()}"
                    )
            elif re.search(r'^\s+value:\s*[^\s"\']\S*#', line):
                issues.append(
                    f"{yf.relative_to(ROOT)}:{line_no}: glued '#' comment on value line: {line.strip()}"
                )
        parsed = load_yaml_file(yf)
        if not isinstance(parsed, list):
            continue
        for entry in parsed:
            if not isinstance(entry, dict):
                continue
            pname = entry.get("name")
            if pname in overrides:
                exp_t = _expected_type(overrides[pname])
                act_v = entry.get("value")
                if type(act_v) is not exp_t:
                    issues.append(
                        f"{yf.relative_to(ROOT)}: pref {pname!r} parsed as {type(act_v).__name__} ({act_v!r}), expected {exp_t.__name__}"
                    )

    return issues


def sync_file(src: Path, dst: Path, check_only: bool) -> list[str]:
    issues: list[str] = []
    src_bytes = src.read_bytes()
    if not dst.exists() or dst.read_bytes() != src_bytes:
        if check_only:
            issues.append(f"{dst.relative_to(ROOT)} is missing or differs from {src.relative_to(ROOT)}")
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            print(f"[apply] Synced {dst.relative_to(ROOT)}")
    return issues


def ensure_line_hook(
    file_path: Path,
    hook_line: str,
    anchor_line: str,
    insert_after: bool,
    check_only: bool,
) -> list[str]:
    issues: list[str] = []
    text = file_path.read_text(encoding="utf-8")
    if hook_line in text:
        return issues

    if anchor_line not in text:
        issues.append(f"{file_path.relative_to(ROOT)}: hook anchor not found: {anchor_line!r}")
        return issues

    if check_only:
        issues.append(f"{file_path.relative_to(ROOT)}: missing hook line {hook_line!r}")
        return issues

    if insert_after:
        new_text = text.replace(anchor_line, f"{anchor_line}\n{hook_line}", 1)
    else:
        new_text = text.replace(anchor_line, f"{hook_line}\n{anchor_line}", 1)

    file_path.write_text(new_text, encoding="utf-8")
    print(f"[apply] Added hook in {file_path.relative_to(ROOT)}")
    return issues


def apply_ui_and_js(check_only: bool) -> list[str]:
    issues: list[str] = []

    # 1. Copy Min Browser CSS & JS modules into src/zen/common/
    issues += sync_file(
        FORK_DIR / "ui" / "min-minimal.css",
        ROOT / "src" / "zen" / "common" / "styles" / "min-minimal.css",
        check_only,
    )
    issues += sync_file(
        FORK_DIR / "ui" / "MinMinimal.mjs",
        ROOT / "src" / "zen" / "common" / "modules" / "MinMinimal.mjs",
        check_only,
    )

    # 2. Register both in src/zen/common/jar.inc.mn
    jar_path = ROOT / "src" / "zen" / "common" / "jar.inc.mn"
    issues += ensure_line_hook(
        jar_path,
        HOOK_JAR_JS,
        "        content/browser/ZenUIManager.mjs                                        (../../zen/common/modules/ZenUIManager.mjs)",
        insert_after=True,
        check_only=check_only,
    )
    issues += ensure_line_hook(
        jar_path,
        HOOK_JAR_CSS,
        "        content/browser/zen-styles/zen-branding.css                             (../../zen/common/styles/zen-branding.css)",
        insert_after=True,
        check_only=check_only,
    )

    # 3. Include min-minimal.css inside zen-theme.css (preprocessed via `*` in jar.inc.mn)
    theme_css = ROOT / "src" / "zen" / "common" / "styles" / "zen-theme.css"
    theme_text = theme_css.read_text(encoding="utf-8")
    if HOOK_CSS not in theme_text:
        if check_only:
            issues.append("src/zen/common/styles/zen-theme.css: missing %include min-minimal.css")
        else:
            theme_css.write_text(
                theme_text.rstrip() + f"\n\n/* MIN-FORK-HOOK */\n{HOOK_CSS}\n",
                encoding="utf-8",
            )
            print("[apply] Added %include min-minimal.css to src/zen/common/styles/zen-theme.css")

    # 4. Load MinMinimal.mjs from ZenPreloadedScripts.js
    preload_js = ROOT / "src" / "zen" / "common" / "ZenPreloadedScripts.js"
    issues += ensure_line_hook(
        preload_js,
        HOOK_PRELOAD,
        '    "chrome://browser/content/ZenUIManager.mjs",',
        insert_after=True,
        check_only=check_only,
    )

    # 4b. Sync & hook MinUnifiedSettings.mjs into the Min Settings window
    issues += sync_file(
        FORK_DIR / "ui" / "MinUnifiedSettings.mjs",
        ROOT / "src" / "zen" / "settings" / "MinUnifiedSettings.mjs",
        check_only,
    )
    settings_jar = ROOT / "src" / "zen" / "settings" / "jar.inc.mn"
    issues += ensure_line_hook(
        settings_jar,
        HOOK_SETTINGS_JAR,
        "        content/browser/zen-components/windows/settings/ZenSettingsWindow.mjs                   (../../zen/settings/ZenSettingsWindow.mjs)",
        insert_after=True,
        check_only=check_only,
    )
    settings_xhtml = ROOT / "src" / "zen" / "settings" / "zen-settings-window.inc.xhtml"
    issues += ensure_line_hook(
        settings_xhtml,
        HOOK_SETTINGS_SCRIPT,
        '  <html:script type="module" src="chrome://browser/content/zen-components/windows/settings/ZenSettingsWindow.mjs"/>',
        insert_after=True,
        check_only=check_only,
    )
    # Widen default Settings window from 760 to 920 to comfortably fit embedded panes
    if settings_xhtml.exists():
        sx_text = settings_xhtml.read_text(encoding="utf-8")
        if 'width="760"' in sx_text:
            if check_only:
                issues.append("src/zen/settings/zen-settings-window.inc.xhtml: width is still 760, expected 920")
            else:
                settings_xhtml.write_text(sx_text.replace('width="760"', 'width="920"', 1), encoding="utf-8")
                print("[apply] Updated default Settings window width to 920")

    # 5. Strip Boosts UI, hide Zen Donate/Mods/Sync & unify Settings/About with Min palette
    css_patches = [
        (
            ROOT / "src" / "zen" / "library" / "zen-library.css",
            """[data-section="boosts"],
zen-library-boosts-section {
  display: none !important;
}""",
        ),
        (
            ROOT / "src" / "zen" / "settings" / "zen-settings-window.css",
            """#zen-settings-links [data-action="open-donate"],
#zen-settings-links [data-action="open-mods"],
#zen-settings-links [data-action="open-more-settings"] {
  display: none !important;
}

:root {
  --min-settings-sidebar-bg:
    radial-gradient(ellipse 95% 48% at 100% 54%, #b1bb69 0%, transparent 72%),
    linear-gradient(172deg, #9bc38d 0%, #9ec786 34%, #a5bd7d 68%, #9db370 100%);
  --zen-settings-sidebar-background: transparent !important;
  --zen-settings-sidebar-translucent-background: transparent !important;
  --zen-settings-sidebar-tint-shadow: none !important;
  --zen-settings-background: light-dark(#f3f6ee, #182019) !important;
  --zen-settings-sticky-background: light-dark(#f3f6ee, #182019) !important;
  --zen-settings-card-background: light-dark(#fafcf7, #202b21) !important;
  --zen-settings-win-card-background: light-dark(#fafcf7, #202b21) !important;
  --zen-settings-win-card-border: light-dark(rgba(30, 45, 26, 0.10), rgba(220, 236, 206, 0.10)) !important;
  --zen-settings-separator-color: light-dark(rgba(30, 45, 26, 0.10), rgba(220, 236, 206, 0.10)) !important;
  --zen-settings-sidebar-border-color: light-dark(rgba(30, 45, 26, 0.14), rgba(220, 236, 206, 0.10)) !important;
  --zen-settings-hover-background: light-dark(rgba(34, 58, 26, 0.10), rgba(220, 236, 206, 0.09)) !important;
  --zen-settings-button-background: light-dark(rgba(63, 106, 52, 0.10), rgba(139, 195, 121, 0.12)) !important;
  --zen-settings-button-background-hover: light-dark(rgba(63, 106, 52, 0.18), rgba(139, 195, 121, 0.19)) !important;
  --zen-settings-heart-color: light-dark(#3f6a34, #8bc379) !important;
  --zen-settings-text-color: light-dark(#1d2b19, #eaf2e3) !important;
  --zen-settings-muted-color: light-dark(#44563d, #a3b89b) !important;
  --color-accent-primary: light-dark(#3f6a34, #8bc379) !important;
  --color-accent-primary-hover: light-dark(#34592b, #9cd08c) !important;
  --zen-primary-color: light-dark(#3f6a34, #8bc379) !important;
}

@media (prefers-color-scheme: dark) {
  :root {
    --min-settings-sidebar-bg:
      radial-gradient(ellipse 95% 48% at 100% 54%, #2b361e 0%, transparent 72%),
      linear-gradient(172deg, #162218 0%, #1b291c 38%, #1e2a1b 70%, #152016 100%);
  }
}

#zen-settings-sidebar {
  background: var(--min-settings-sidebar-bg) !important;
  border-inline-end: 1px solid var(--zen-settings-sidebar-border-color) !important;
  box-shadow: none !important;
  color: light-dark(#1d2b19, #eaf2e3) !important;
}

#zen-settings-filter-box {
  background: light-dark(rgba(233, 239, 222, 0.55), rgba(220, 236, 206, 0.10)) !important;
  border: 1px solid light-dark(rgba(30, 45, 26, 0.16), rgba(220, 236, 206, 0.14)) !important;
}

#zen-settings-sidebar .zen-settings-category {
  color: light-dark(#1d2b19, #eaf2e3) !important;
}

#zen-settings-sidebar .zen-settings-category:hover {
  background: light-dark(rgba(34, 58, 26, 0.10), rgba(220, 236, 206, 0.09)) !important;
}

#zen-settings-sidebar .zen-settings-category[aria-selected="true"],
#zen-settings-firefox-links .zen-settings-category[aria-selected="true"] {
  background: light-dark(#e9efde, rgba(220, 236, 206, 0.16)) !important;
  color: light-dark(#1d2b19, #eaf2e3) !important;
  font-weight: 600 !important;
}

#min-embedded-prefs-wrapper {
  flex: 1;
  min-height: 0;
  width: 100%;
  display: flex;
  flex-direction: column;
  background: var(--zen-settings-background);
}

#min-embedded-prefs-wrapper[hidden] {
  display: none !important;
}

#min-embedded-prefs {
  flex: 1;
  width: 100%;
  height: 100%;
  border: none;
  background: var(--zen-settings-background);
}

:root.min-embedded-active #zen-settings-header {
  padding-bottom: 8px;
}

:root.min-embedded-active #zen-settings-title {
  margin: 0;
}""",
        ),
        (
            ROOT / "src" / "zen" / "about" / "zen-about.css",
            """#zen-about-donate {
  display: none !important;
}

:root {
  background:
    radial-gradient(ellipse 95% 48% at 100% 54%, #b1bb69 0%, transparent 72%),
    linear-gradient(172deg, #9bc38d 0%, #9ec786 34%, #a5bd7d 68%, #9db370 100%) !important;
  color: light-dark(#1d2b19, #eaf2e3) !important;
}

@media (prefers-color-scheme: dark) {
  :root {
    background:
      radial-gradient(ellipse 95% 48% at 100% 54%, #2b361e 0%, transparent 72%),
      linear-gradient(172deg, #162218 0%, #1b291c 38%, #1e2a1b 70%, #152016 100%) !important;
  }
}""",
        ),
        (
            ROOT / "src" / "browser" / "themes" / "shared" / "preferences" / "zen-preferences.css",
            """#category-zen-marketplace,
#category-sync,
#policies-container {
  display: none !important;
}

:root {
  --min-green-sidebar-bg:
    radial-gradient(ellipse 95% 48% at 100% 54%, #b1bb69 0%, transparent 72%),
    linear-gradient(172deg, #9bc38d 0%, #9ec786 34%, #a5bd7d 68%, #9db370 100%);
  --background-color-canvas: light-dark(#f3f6ee, #182019) !important;
  --in-content-page-background: light-dark(#f3f6ee, #182019) !important;
  --background-color-box: light-dark(#fafcf7, #202b21) !important;
  --in-content-box-background: light-dark(#fafcf7, #202b21) !important;
  --in-content-border-color: light-dark(rgba(30, 45, 26, 0.10), rgba(220, 236, 206, 0.10)) !important;
  --border-color-card: light-dark(rgba(30, 45, 26, 0.10), rgba(220, 236, 206, 0.10)) !important;
  --color-accent-primary: light-dark(#3f6a34, #8bc379) !important;
  --color-accent-primary-hover: light-dark(#34592b, #9cd08c) !important;
  --color-accent-primary-active: light-dark(#2a4822, #aadb9c) !important;
  --button-background-color-primary: light-dark(#3f6a34, #8bc379) !important;
  --button-background-color-primary-hover: light-dark(#34592b, #9cd08c) !important;
  --button-text-color-primary: light-dark(#f5f9f0, #132014) !important;
  --focus-outline-color: light-dark(#3f6a34, #8bc379) !important;
  --in-content-text-color: light-dark(#1d2b19, #eaf2e3) !important;
  --text-color-deemphasized: light-dark(#44563d, #a3b89b) !important;
  font-family: 'Segoe UI Variable', 'Segoe UI', system-ui, sans-serif !important;
}

@media (prefers-color-scheme: dark) {
  :root {
    --min-green-sidebar-bg:
      radial-gradient(ellipse 95% 48% at 100% 54%, #2b361e 0%, transparent 72%),
      linear-gradient(172deg, #162218 0%, #1b291c 38%, #1e2a1b 70%, #152016 100%);
  }
}

#preferences-body,
#preferences-stack,
.main-content,
#search-container {
  background-color: light-dark(#f3f6ee, #182019) !important;
}

#categories {
  --page-nav-margin-inline-start: 0px !important;
  --page-nav-border-color: light-dark(rgba(30, 45, 26, 0.14), rgba(220, 236, 206, 0.10)) !important;
  --page-nav-button-text-color: light-dark(#1d2b19, #eaf2e3) !important;
  --page-nav-button-text-color-selected: light-dark(#1d2b19, #eaf2e3) !important;
  --page-nav-button-background-color-hover: light-dark(rgba(34, 58, 26, 0.10), rgba(220, 236, 206, 0.09)) !important;
  --page-nav-button-background-color-selected: light-dark(#e9efde, rgba(220, 236, 206, 0.16)) !important;
  --page-nav-button-indicator-background-color: light-dark(#3f6a34, #8bc379) !important;
  background: var(--min-green-sidebar-bg) !important;
  padding-inline: 16px 12px !important;
  box-sizing: border-box !important;
}

moz-card {
  --card-background-color: light-dark(#fafcf7, #202b21) !important;
  --card-border-color: light-dark(rgba(30, 45, 26, 0.10), rgba(220, 236, 206, 0.10)) !important;
  --card-border-radius: 10px !important;
  --card-box-shadow: none !important;
}""",
        ),
    ]
    for css_file, css_body in css_patches:
        issues += ensure_css_block(css_file, CSS_BLOCK_BEGIN, CSS_BLOCK_END, css_body, check_only)

    return issues


def ensure_css_block(
    file_path: Path,
    marker_begin: str,
    marker_end: str,
    css_body: str,
    check_only: bool,
) -> list[str]:
    issues: list[str] = []
    if not file_path.exists():
        issues.append(f"{file_path.relative_to(ROOT)}: file not found")
        return issues

    original = file_path.read_text(encoding="utf-8")
    block = f"{marker_begin}\n{css_body.strip()}\n{marker_end}"

    if marker_begin in original and marker_end in original:
        updated = re.sub(
            rf"{re.escape(marker_begin)}.*?{re.escape(marker_end)}",
            block,
            original,
            flags=re.S,
        )
    else:
        updated = original.rstrip() + "\n\n" + block + "\n"

    if updated != original:
        if check_only:
            issues.append(f"{file_path.relative_to(ROOT)}: missing or outdated MIN-FORK-CSS block")
        else:
            file_path.write_text(updated, encoding="utf-8")
            print(f"[apply] Updated CSS block in {file_path.relative_to(ROOT)}")
    return issues


LOCALE_REPLACEMENTS: list[tuple[str, list[tuple[str, str]]]] = [
    (
        "locales/en-US/browser/browser/zen-library.ftl",
        [
            (".label = Hide from Zen", ".label = Hide from Min"),
            ("in the Zen Library.", "in the Min Library."),
            (".tooltiptext = Donate to Zen", ".tooltiptext = Donate to Min"),
            ("= Little Zen", "= Little Min"),
        ],
    ),
    (
        "locales/en-US/browser/browser/zen-general.ftl",
        [
            ("= Zen now syncs windows", "= Min now syncs windows"),
            ("= Little Zen", "= Little Min"),
            (">Little Zen</i>", ">Little Min</i>"),
        ],
    ),
    (
        "locales/en-US/browser/browser/zen-boosts.ftl",
        [
            ("= Add this Boost to Zen?", "= Add this Boost to Min?"),
        ],
    ),
    (
        "locales/en-US/browser/browser/zen-share.ftl",
        [
            ("= Add Space to Zen", "= Add Space to Min"),
            ("= Add Folder to Zen", "= Add Folder to Min"),
            ("= Zen uploads a copy", "= Min uploads a copy"),
        ],
    ),
    (
        "locales/en-US/browser/browser/preferences/zen-preferences.ftl",
        [
            ("= Zen Mods", "= Min Mods"),
        ],
    ),
]


def apply_locales(check_only: bool) -> list[str]:
    issues: list[str] = []
    for rel_path, replacements in LOCALE_REPLACEMENTS:
        ftl_path = ROOT / rel_path
        if not ftl_path.exists():
            issues.append(f"{rel_path}: file not found")
            continue
        original = ftl_path.read_text(encoding="utf-8")
        updated = original
        for old, new in replacements:
            if old in updated:
                if check_only:
                    issues.append(f"{rel_path}: still contains {old!r}")
                else:
                    updated = updated.replace(old, new)
        if not check_only and updated != original:
            ftl_path.write_text(updated, encoding="utf-8")
            print(f"[apply] Updated locale strings in {rel_path}")
    return issues


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply Min Browser fork overlay")
    parser.add_argument("--check", action="store_true", help="Verify overlay state without modifying files")
    parser.add_argument("--branding", action="store_true", help="Also regenerate branding icons in configs/branding/release/")
    args = parser.parse_args()

    brand = json.loads(BRAND_JSON.read_text(encoding="utf-8"))

    issues: list[str] = []
    issues += apply_surfer_json(brand, check_only=args.check)
    issues += apply_mozconfig(brand, check_only=args.check)
    issues += apply_prefs(check_only=args.check)
    issues += apply_ui_and_js(check_only=args.check)
    issues += apply_locales(check_only=args.check)

    if args.branding and not args.check:
        subprocess.run([sys.executable, str(FORK_DIR / "generate-branding.py")], check=True)

    if issues:
        print("\n[apply] CHECK FAILED / ISSUES FOUND:", file=sys.stderr)
        for item in issues:
            print(f"  - {item}", file=sys.stderr)
        sys.exit(1)

    if args.check:
        print("[apply] CHECK PASSED — all Min Browser hooks, branding config, prefs, and UI files are in sync.")
    else:
        print("[apply] Done — Min Browser overlay applied cleanly.")


if __name__ == "__main__":
    main()
