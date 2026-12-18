#!/usr/bin/env python3
import shutil
import subprocess
import sys
from pathlib import Path

PO_ROOT = Path("translations") / "po"
MO_ROOT = Path("translations") / "mo"
DOMAIN = "retroshine"


def main() -> int:
    result = subprocess.run(['sudo', 'apt-get', 'install', '-y', 'gettext'])
    if result.returncode != 0:
        print(f"  could not install gettext", file=sys.stderr)
        failures += 1
    msgfmt = shutil.which("msgfmt")
    if msgfmt is None:
        print("Error: msgfmt not found on PATH (install GNU gettext tools).", file=sys.stderr)
        return 1

    failures = 0

    # Equivalent of: for /D %%L in ("translations\po\??")
    for lang_dir in sorted(p for p in PO_ROOT.glob("??") if p.is_dir()):
        lang = lang_dir.name

        po_file = PO_ROOT / lang / f"{DOMAIN}.po"
        mo_dir = MO_ROOT / lang / "LC_MESSAGES"
        mo_file = mo_dir / f"{DOMAIN}.mo"

        if po_file.is_file():
            print(f"Compiling {po_file}")
            mo_dir.mkdir(parents=True, exist_ok=True)
            result = subprocess.run([msgfmt, str(po_file), "-o", str(mo_file)])
            if result.returncode != 0:
                print(f"  msgfmt failed for {lang} (exit code {result.returncode})", file=sys.stderr)
                failures += 1
        else:
            print(f"Skipping {lang} (no {DOMAIN}.po found)")

    print()
    print("Done." if not failures else f"Done with {failures} failure(s).")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
