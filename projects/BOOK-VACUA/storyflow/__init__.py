"""BOOK-VACUA Storyflow Sync: cross-session story capture.

Layer map (hardware metaphor to code):
  bootloader  -> boot.bootstrap      startup pull + contract + tray
  drivers     -> drivers.LocalFS/GitFS   atomic storage adapters
  kernel      -> sar + ledger        records and the shared story state
  circuits    -> resolve             9 deterministic conflict rules
  mesh        -> inbox/ + ledger/    append-only per-session inboxes,
                                     single-writer shared ledger
  power source-> bus.PowerBus        budgeted, prioritized, backoff traffic
"""
from .sar import SAR, SALError, new_sar_id  # noqa: F401
from .ledger import Ledger  # noqa: F401
from .bus import PowerBus  # noqa: F401
from .integrator import Integrator, IntegrateReport  # noqa: F401
from . import resolve as circuits  # noqa: F401
from .steps import push, pull, checkpoint_prompt  # noqa: F401
from .boot import bootstrap  # noqa: F401

__version__ = "0.1.0"
