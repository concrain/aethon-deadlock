"""aethon-deadlock — deadlock prevention and detection primitives."""

from .exceptions import (
    AcquisitionOrderViolation,
    AcquireTimeout,
    DeadlockDetected,
    DeadlockError,
    LeaseError,
    LeaseExpired,
    LeaseNotHeld,
    StaleFenceError,
)
from .detector import AsyncDeadlockDetector, DeadlockDetector, Strategy
from .fenced_writer import AsyncFencedWriter, FencedWriter
from .lease import AsyncLeaseManager, LeaseManager
from .resource_graph import AsyncResourceGraph, ResourceGraph
from .resource_order import ResourceOrder
from .results import (
    CycleCheckResult,
    CycleFound,
    DetectionResult,
    LeaseAcquired,
    LeaseDenied,
    LeaseReleased,
    LeaseRenewed,
    LeaseResult,
    LeaseTimeout,
    NoCycle,
)
from .scoped_gate import ScopedGate

__version__ = "0.1.0"

__all__ = [
    "AcquisitionOrderViolation",
    "AcquireTimeout",
    "AsyncDeadlockDetector",
    "AsyncFencedWriter",
    "AsyncLeaseManager",
    "AsyncResourceGraph",
    "CycleCheckResult",
    "CycleFound",
    "DeadlockDetected",
    "DeadlockDetector",
    "DeadlockError",
    "DetectionResult",
    "FencedWriter",
    "LeaseAcquired",
    "LeaseDenied",
    "LeaseError",
    "LeaseExpired",
    "LeaseManager",
    "LeaseNotHeld",
    "LeaseReleased",
    "LeaseRenewed",
    "LeaseResult",
    "LeaseTimeout",
    "NoCycle",
    "ResourceGraph",
    "ResourceOrder",
    "ScopedGate",
    "StaleFenceError",
    "Strategy",
    "__version__",
]
