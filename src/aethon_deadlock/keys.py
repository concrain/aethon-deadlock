"""The keys the deadlock library writes (brain/lib/keys.yaml session.lease, session.graph.*): one builder each, the hash tag the cluster slot."""


def lease_key(scope: str, resource_id: str) -> str:
    return f"session:lease:{{{scope}}}:{resource_id}"


def edges_key(scope: str) -> str:
    return f"session:graph:{{{scope}}}:edges"


def holds_key(scope: str) -> str:
    return f"session:graph:{{{scope}}}:holds"
