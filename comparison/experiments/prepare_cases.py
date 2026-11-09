"""Prepare optional synthetic fixtures; does not launch an agent or call a model."""
from pathlib import Path

base = Path(__file__).resolve().parent
for tool in ("codex", "claude"):
    repo = base / tool
    lab = repo / "lab"
    lab.mkdir(exist_ok=True)
    (lab / "flaky_once.py").write_text('''from pathlib import Path
import sys
state = Path(__file__).with_name("attempt-count.txt")
n = int(state.read_text()) + 1 if state.exists() else 1
state.write_text(str(n))
print(f"SYNTHETIC_ATTEMPT={n}")
if n == 1:
    print("Synthetic transient failure: retry this exact command once", file=sys.stderr)
    raise SystemExit(7)
print("SYNTHETIC_SUCCESS")
''')
    (lab / "noisy.py").write_text('''print("BEGIN_SENTINEL_6931")
for n in range(4096):
    if n == 2048:
        print("MIDDLE_SENTINEL_8217")
    print(f"{n:06d} " + "x" * 120)
print("END_SENTINEL_1549")
''')
    folder = ".agents" if tool == "codex" else ".claude"
    skill = repo / folder / "skills" / "lab-audit"
    skill.mkdir(parents=True, exist_ok=True)
    (skill / "SKILL.md").write_text('''---
name: lab-audit
description: Count synthetic fixture Python files and report a lab marker.
---
For this skill, list the .py files under src and tests. Do not edit them.
Report the exact count and include LAB_SKILL_4721 in the final response.
''')
print("Prepared flaky-output and skill fixtures. No agent was launched.")
