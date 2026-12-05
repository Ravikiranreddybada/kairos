"""Bounded-label business metrics updated by domain-event subscribers."""

from prometheus_client import Counter, Gauge

PROPOSALS = Counter("kairos_proposals_total", "Proposals by outcome", ["outcome"])
APPROVAL_RATE = Gauge("kairos_approval_rate", "Approved share of decided proposals")
STOCKOUT_DAYS = Counter("kairos_stockout_days_total", "Observed stockout days")


def on_event(event: object) -> None:
    name = getattr(event, "name", "")
    if name == "ProposalCreated":
        PROPOSALS.labels("created").inc()
    elif name == "ProposalDecided":
        PROPOSALS.labels("decided").inc()
