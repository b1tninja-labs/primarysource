"""One-shot: every gated collection (terms variable name), and which variables the main checkout's .env sets."""

from __future__ import annotations

import re
from pathlib import Path

from primarysource.terms import FETCH_GATES

pattern = re.compile(r"Terms\(\s*[\"']([a-z0-9_]+)[\"']")
gated: set[str] = set()
for path in Path("primarysource").rglob("*.py"):
    for match in pattern.finditer(path.read_text(encoding="utf-8")):
        gated.add(match.group(1))
# the elf/dwarf fetch gate uses the variable directly; sysvabi's is `Spec.gated_trees`
gated |= {"elf", "dwarf", "sysvabi", "openssh"}
gated |= set(FETCH_GATES)
print("gated collections:", sorted(gated))
print("expected variables:")
for name in sorted(gated):
    print(f"PRIMARYSOURCE_{name.upper()}_ACCEPT_TERMS")

env = Path("D:/code/primarysource/.env").read_text(encoding="utf-8-sig")
set_keys = [
    line.split("=", 1)[0].strip()
    for line in env.splitlines()
    if line.strip() and not line.strip().startswith("#") and "=" in line
]
print("\nvariables set in the main checkout's .env:")
for key in sorted(set_keys):
    print(" ", key)
