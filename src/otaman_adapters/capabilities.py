"""Adapter capability declarations for the Otaman routing contract.

This module defines ``DataClassification`` and ``AdapterCapabilities`` — the
types that adapters use to declare which data sensitivity tiers their default
backend is certified to handle.

**Source of truth**: this module.  ``AdapterCapabilities`` lives here and
nowhere else — there is no such class in ``otaman-core``.  Every consumer of
the compliance vocabulary (the ``routing-policy`` capability spec, the
otaman-router research documents, and the router engine when it exists)
asserts against the field on this class, never a local copy.

Ruled by ``routing-compliance-intersection`` design D2, which corrected the
earlier claim — made in this docstring — that ``otaman_core.routing`` was the
source of truth.  It is not: core's ``otaman-router-v1-design`` task 1.4
delivered a research document, not a published module, so the import that
claim implied would have pointed three consumers at a class that does not
exist.  Do not reinstate it without a contract change; a future move to core
is a deliberate decision, not an assumed inevitability.

**Canonical spelling**: the field is ``compliance``.  ``allowed_classifications``
and ``compliance_clearances`` are known drift spellings from the router
research docs and are not valid here; see ``TestComplianceVocabularySeam``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class DataClassification(str, Enum):
    """Ordered sensitivity tiers for data handled in a task.

    The canonical data-classification levels used by the platform's routing
    layer.  Defined here, not mirrored from elsewhere (design D2).

    INTERNAL   — non-public data with no regulatory label; suitable for any
                 backend the operator has vetted.
    SENSITIVE  — commercially sensitive / contractually restricted data; no
                 specific regulation, but confidentiality obligations exist.
    PII        — Personally Identifiable Information (GDPR/CCPA); requires a
                 signed Data Processing Agreement (DPA) with the backend.
    PHI        — Protected Health Information (HIPAA); requires a signed BAA.
    REGULATED  — Catch-all for non-PHI regulated data: PCI-DSS, ITAR/EAR,
                 EU sovereign requirements, government-classified content.
                 Typically requires on-premises or sovereignty-certified cloud.
    """

    INTERNAL = "internal"
    SENSITIVE = "sensitive"
    PII = "pii"
    PHI = "phi"
    REGULATED = "regulated"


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
