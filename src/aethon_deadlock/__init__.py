"""aethon-deadlock — deadlock prevention and detection primitives."""

from .detector import AsyncDeadlockDetector, DeadlockDetector, Strategy
from .exceptions import (
    AcquireTimeout,
    AcquisitionOrderViolation,
    DeadlockDetected,
    DeadlockError,
    LeaseError,
    LeaseExpired,
    LeaseNotHeld,
    StaleFenceError,
)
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
    "AcquireTimeout",
    "AcquisitionOrderViolation",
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
