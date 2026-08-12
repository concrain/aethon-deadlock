"""aethon-deadlock — deadlock prevention and detection primitives."""

from .exceptions import (
    AcquisitionOrderViolation,
    DeadlockDetected,
    DeadlockError,
    LeaseError,
    LeaseExpired,
    LeaseNotHeld,
)
from .detector import AsyncDeadlockDetector, DeadlockDetector, Strategy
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
    NoCycle,
)
from .scoped_gate import ScopedGate

__version__ = "0.1.0"

__all__ = [
    "AcquisitionOrderViolation",
    "AsyncDeadlockDetector",
    "AsyncLeaseManager",
    "AsyncResourceGraph",
    "CycleCheckResult",
    "CycleFound",
    "DeadlockDetected",
    "DeadlockDetector",
    "DeadlockError",
    "DetectionResult",
    "LeaseAcquired",
    "LeaseDenied",
    "LeaseError",
    "LeaseExpired",
    "LeaseManager",
    "LeaseNotHeld",
    "LeaseReleased",
    "LeaseRenewed",
    "LeaseResult",
    "NoCycle",
    "ResourceGraph",
    "ResourceOrder",
    "ScopedGate",
    "Strategy",
    "__version__",
]
