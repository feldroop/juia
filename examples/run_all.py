"""Run every example script and report which ones failed.

Each example runs in its own process, one at a time: they drive a real Edge
window and physical input needs that window in the foreground, so running them
concurrently would make them interfere with each other.

Run it with the project's environment::

    uv run python examples/run_all.py

Every example is attempted even if an earlier one fails; its output is shown as
it runs, and the exit status is non-zero if any of them failed.
"""

import subprocess
import sys
import time
from pathlib import Path

EXAMPLES_DIR = Path(__file__).resolve().parent

#: ``edge.py`` holds shared helpers and this runner is not an example itself.
_IGNORED_STEMS = {"edge", "run_all"}


def example_scripts() -> list[Path]:
    """Return the runnable example scripts, in a stable order."""
    return sorted(path for path in EXAMPLES_DIR.glob("*.py") if path.stem not in _IGNORED_STEMS)


def run(script: Path) -> bool:
    """Run one example and report whether it succeeded."""
    print(f"--- {script.name} ---", flush=True)
    started = time.perf_counter()
    result = subprocess.run([sys.executable, str(script)], check=False)
    elapsed = time.perf_counter() - started

    if result.returncode == 0:
        print(f"PASS ({elapsed:.1f}s)", flush=True)
        return True
    print(f"FAIL (exit {result.returncode}, {elapsed:.1f}s)", flush=True)
    return False


def main() -> int:
    scripts = example_scripts()
    if not scripts:
        print(f"no example scripts found in {EXAMPLES_DIR}")
        return 1

    failed = [script.name for script in scripts if not run(script)]

    print()
    print(f"{len(scripts) - len(failed)} passed, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
