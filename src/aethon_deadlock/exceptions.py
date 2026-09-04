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


class AcquireTimeout(LeaseError):
    """Blocking acquire exceeded timeout without acquiring the lease."""

    def __init__(self, resource_id: str, owner: str, waited_seconds: float) -> None:
        self.resource_id = resource_id
        self.owner = owner
        self.waited_seconds = waited_seconds
        super().__init__(
            f"Acquire timeout after {waited_seconds:.1f}s on {resource_id!r} (owner={owner!r})"
        )


class StaleFenceError(LeaseError):
    """Fenced write rejected — presented fence token is stale."""

    def __init__(self, presented_token: int, current_token: int) -> None:
        self.presented_token = presented_token
        self.current_token = current_token
        super().__init__(
            f"Stale fence token: presented={presented_token}, current={current_token}"
        )


class AcquisitionOrderViolation(DeadlockError):
    """Resource acquisition violates the declared ordering."""

    def __init__(self, resource: str, held: frozenset[str]) -> None:
        self.resource = resource
        self.held = held
        super().__init__(
            f"Cannot acquire {resource!r} while holding higher-ranked resources: {held}"
        )
