"""Exception hierarchy for deadlock prevention and detection."""


class DeadlockError(RuntimeError):
    """Base exception for all deadlock-related errors."""


class DeadlockDetected(DeadlockError):
    """A cycle was found in the wait-for graph."""

    def __init__(self, cycle: tuple[str, ...], resources: tuple[str, ...]) -> None:
        self.cycle = cycle
        self.resources = resources
        actors = " -> ".join(cycle)
        super().__init__(f"Deadlock detected: {actors}")


class LeaseError(DeadlockError):
    """Base for lease operation failures."""


class LeaseExpired(LeaseError):
    """Operation attempted on an expired lease."""


class LeaseNotHeld(LeaseError):
    """Release or renew attempted by non-holder."""


class AcquisitionOrderViolation(DeadlockError):
    """Resource acquisition violates the declared ordering."""

    def __init__(self, resource: str, held: frozenset[str]) -> None:
        self.resource = resource
        self.held = held
        super().__init__(
            f"Cannot acquire {resource!r} while holding higher-ranked resources: {held}"
        )
