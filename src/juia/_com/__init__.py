"""Internal COM interaction layer. Not part of the public API."""

import sys

# COM apartment policy: prefer the multithreaded apartment (MTA), as pywinauto
# and FlaUI do, but never override a mode the host application already chose.
# comtypes initializes the importing thread's apartment on first import, so this
# must run before anything in this package imports comtypes (i.e. ``uia`` below,
# or ``errors``). Importing any ``juia._com.*`` submodule runs this first.
if "comtypes" not in sys.modules and not hasattr(sys, "coinit_flags"):
    # comtypes reads this documented-but-untyped attribute at import time.
    sys.coinit_flags = 0  # ty: ignore[unresolved-attribute]  # 0 is COINIT_MULTITHREADED

from juia._com.uia import NativeElement, Uia, control_type_of

__all__ = ["NativeElement", "Uia", "control_type_of"]
