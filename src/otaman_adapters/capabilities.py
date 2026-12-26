"""Adapter capability declarations for the Otaman routing contract.

This module defines ``DataClassification`` and ``AdapterCapabilities`` — the
types that adapters use to declare which data sensitivity tiers their default
backend is certified to handle.

**Source of truth — the two types differ, and conflating them is the error
this paragraph exists to prevent.**  ``routing-compliance-intersection``
design D2 first ruled both canonical here; its own correction (ruled
2026-12-25, recorded as D2b) split them:

* ``AdapterCapabilities`` — **canonical here.**  The DECLARATION: which
  clearances a given adapter grants.  It lives in this module and nowhere
  else; there is no such class in ``otaman-core``.  Every consumer asserts
  against the ``compliance`` field on this class, never a local copy.
* ``DataClassification`` — **canonical in** ``otaman_core.routing`` (core
  #154).  The VOCABULARY: the tiers a declaration draws from.  The copy below
  is a deliberate, locked interim, not the home.

The migration of the enum is held (D2b part 1) because core publishes no
artifact a consumer can import — no publish workflow, newest tag predates the
routing module, PyPI 404s.  Whether this package accepts a hard dependency on
core once that is solved is adapters-agent's call (D2b part 3) and is taken
when the migration is scheduled, not under release pressure.

While both definitions exist, ``TestInterimVocabularyDuplicationLock`` asserts
they agree — members, wire values, ``str`` backing, and the cross-class
membership rule 1 actually relies on.  Two definitions with that lock are a
stated interim; two without it are the defect (D2b part 2).

**Canonical spelling**: the field is ``compliance``.  ``allowed_classifications``
and ``compliance_clearances`` are known drift spellings from the router
research docs and are not valid here; see ``TestComplianceVocabularySeam``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class DataClassification(str, Enum):
    """Ordered sensitivity tiers for data handled in a task.

    **Not canonical here.**  The canonical home is ``otaman_core.routing``
    (design D2b, superseding D2's original ruling).  This definition is a
    locked interim copy, kept only because core publishes no importable
    artifact yet, and deleted — not relaxed — when the migration lands.

    Byte-identical to core's by requirement, and held that way by
    ``TestInterimVocabularyDuplicationLock``.  Do not edit a member or a value
    here without making the same edit in core: this enum gates PHI routing,
    and the two are compared across repos by string equality.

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
