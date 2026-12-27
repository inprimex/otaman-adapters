"""Adapter capability declarations for the Otaman routing contract.

This module defines ``AdapterCapabilities`` — how an adapter declares which
data sensitivity tiers its default backend is certified to handle — and
re-exports ``DataClassification``, the vocabulary those tiers are drawn from,
from its canonical home in ``otaman_core.routing``.

**Source of truth — the two types differ, and conflating them is the error
this paragraph exists to prevent.**  ``routing-compliance-intersection``
design D2 first ruled both canonical here; its correction (D2b) split them,
and the migration completed 2026-12-27:

* ``AdapterCapabilities`` — **canonical here.**  The DECLARATION: which
  clearances a given adapter grants.  It lives in this module and nowhere
  else; there is no such class in ``otaman-core``.  Every consumer asserts
  against the ``compliance`` field on this class, never a local copy.
* ``DataClassification`` — **canonical in** ``otaman_core.routing``, and
  imported from there above.  The VOCABULARY: the tiers a declaration draws
  from.  The local copy that stood here during the migration is gone, along
  with the equality lock that held it to core's.

``otaman-core`` is pinned by sha in ``project.dependencies`` — not by version,
which cannot identify a core build (its declared version has not moved since
before the routing module existed).  Per spec-agent's ruling 20261227T014541,
core REQUESTS a pin bump and names the symbol; do not bump on core's merges.

**Canonical spelling**: the field is ``compliance``.  ``allowed_classifications``
and ``compliance_clearances`` are known drift spellings from the router
research docs and are not valid here; see ``TestComplianceVocabularySeam``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Re-exported: `DataClassification` is core's as of the vocabulary move, but
# consumers importing it from `otaman_adapters` keep working. `AdapterCapabilities`
# below is still ours and still authoritative.
from otaman_core.routing import DataClassification

__all__ = ["AdapterCapabilities", "DataClassification"]


@dataclass(frozen=True)
class AdapterCapabilities:
    """Declares what an adapter's default backend is certified to handle.

    ``compliance`` lists the ``DataClassification`` tiers the adapter's
    *default* backend configuration is cleared for.  Higher tiers (PHI,
    REGULATED) require the operator to configure a backend with appropriate
    certifications (BAA, sovereignty cert, on-prem vLLM).

    The router's compliance rule (rule 1) performs a membership check:
    ``task_classification in adapter.capabilities.compliance``.

    Attributes:
        compliance: Ordered list of DataClassification values this adapter's
            default backend handles.  May be overridden at deployment time
            via ``routing.yaml`` per-backend configuration.
        notes: Optional human-readable explanation of compliance posture,
            useful for operator documentation and audit trails.
    """

    compliance: tuple[DataClassification, ...] = field(default_factory=tuple)
    notes: str = ""

    @classmethod
    def for_levels(
        cls,
        *levels: DataClassification,
        notes: str = "",
    ) -> AdapterCapabilities:
        """Convenience constructor — pass levels as positional args."""
        return cls(compliance=tuple(levels), notes=notes)

    def clears(self, classification: DataClassification) -> bool:
        """Return True if this adapter is cleared for the given classification."""
        return classification in self.compliance
