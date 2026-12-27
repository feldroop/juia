"""Run every example script and report which ones failed.

Each example runs in its own process, one at a time: they drive a real Edge
window and physical input needs that window in the foreground, so running them
concurrently would make them interfere with each other. One warm Edge host is
started up front; ``launch_edge`` examples load their page as a tab in that
host's single window, so they skip the slow cold start and no extra Edge window
appears.

Run it with the project's environment::

    uv run python examples/run_all.py

Every example is attempted even if an earlier one fails; its output is shown as
it runs, and the exit status is non-zero if any of them failed.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

from common.edge import EDGE_WARM_PROFILE_ENV, warm_edge_host

EXAMPLES_DIR = Path(__file__).resolve().parent

#: This runner is not an example; shared helpers live in ``common/``.
_IGNORED_STEMS = {"run_all"}


def example_scripts() -> list[Path]:
    """Return the runnable example scripts, in a stable order."""
    return sorted(path for path in EXAMPLES_DIR.glob("*.py") if path.stem not in _IGNORED_STEMS)


def run(script: Path, *, env: dict[str, str]) -> bool:
    """Run one example and report whether it succeeded."""
    print(f"--- {script.name} ---", flush=True)
    started = time.perf_counter()
    result = subprocess.run([sys.executable, str(script)], check=False, env=env)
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

    with warm_edge_host() as profile:
        env = os.environ.copy()
        env[EDGE_WARM_PROFILE_ENV] = profile
        failed = [script.name for script in scripts if not run(script, env=env)]

    print()
    print(f"{len(scripts) - len(failed)} passed, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
