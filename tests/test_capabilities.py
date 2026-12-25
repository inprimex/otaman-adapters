"""Tests for AdapterCapabilities + compliance declarations — task 4.1 / 4.2.

Covers:
- DataClassification enum values + behaviour
- AdapterCapabilities construction + clears() method
- Compliance declarations on each adapter
- Backward compatibility: adding .capabilities does not break existing tests
"""

from __future__ import annotations

import pytest

from otaman_adapters import (
    AdapterCapabilities,
    ClaudeCodeAdapter,
    DataClassification,
    GeminiApiAdapter,
    GeminiCliAdapter,
    OpenAIAgentsAdapter,
)

# ---------------------------------------------------------------------------
# DataClassification
# ---------------------------------------------------------------------------


class TestDataClassification:
    def test_all_five_values_present(self):
        values = {dc.value for dc in DataClassification}
        assert values == {"internal", "sensitive", "pii", "phi", "regulated"}

    def test_string_enum_values(self):
        assert DataClassification.INTERNAL == "internal"
        assert DataClassification.SENSITIVE == "sensitive"
        assert DataClassification.PII == "pii"
        assert DataClassification.PHI == "phi"
        assert DataClassification.REGULATED == "regulated"

    def test_usable_as_set_member(self):
        s = {DataClassification.INTERNAL, DataClassification.SENSITIVE}
        assert DataClassification.INTERNAL in s
        assert DataClassification.PHI not in s


# ---------------------------------------------------------------------------
# AdapterCapabilities
# ---------------------------------------------------------------------------


class TestAdapterCapabilities:
    def test_for_levels_convenience_constructor(self):
        caps = AdapterCapabilities.for_levels(
            DataClassification.INTERNAL,
            DataClassification.SENSITIVE,
        )
        assert DataClassification.INTERNAL in caps.compliance
        assert DataClassification.SENSITIVE in caps.compliance
        assert DataClassification.PHI not in caps.compliance

    def test_clears_returns_true_for_declared_level(self):
        caps = AdapterCapabilities.for_levels(DataClassification.INTERNAL)
        assert caps.clears(DataClassification.INTERNAL) is True

    def test_clears_returns_false_for_undeclared_level(self):
        caps = AdapterCapabilities.for_levels(DataClassification.INTERNAL)
        assert caps.clears(DataClassification.PHI) is False

    def test_empty_compliance_clears_nothing(self):
        caps = AdapterCapabilities()
        for dc in DataClassification:
            assert caps.clears(dc) is False

    def test_notes_field(self):
        caps = AdapterCapabilities.for_levels(
            DataClassification.INTERNAL,
            notes="test note",
        )
        assert caps.notes == "test note"

    def test_frozen_immutable(self):
        caps = AdapterCapabilities.for_levels(DataClassification.INTERNAL)
        with pytest.raises((AttributeError, TypeError)):
            caps.notes = "changed"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# ClaudeCodeAdapter compliance
# ---------------------------------------------------------------------------


class TestClaudeCodeAdapterCompliance:
    def test_has_capabilities_attribute(self):
        assert hasattr(ClaudeCodeAdapter, "capabilities")

    def test_capabilities_is_adapter_capabilities_instance(self):
        assert isinstance(ClaudeCodeAdapter.capabilities, AdapterCapabilities)

    def test_clears_internal(self):
        assert ClaudeCodeAdapter.capabilities.clears(DataClassification.INTERNAL)

    def test_clears_sensitive(self):
        assert ClaudeCodeAdapter.capabilities.clears(DataClassification.SENSITIVE)

    def test_does_not_clear_phi_by_default(self):
        # Anthropic standard API: no BAA → PHI not cleared by default
        assert not ClaudeCodeAdapter.capabilities.clears(DataClassification.PHI)

    def test_does_not_clear_regulated_by_default(self):
        assert not ClaudeCodeAdapter.capabilities.clears(DataClassification.REGULATED)

    def test_does_not_clear_pii_by_default(self):
        assert not ClaudeCodeAdapter.capabilities.clears(DataClassification.PII)

    def test_capabilities_accessible_on_instance(self):
        adapter = ClaudeCodeAdapter()
        assert adapter.capabilities is ClaudeCodeAdapter.capabilities

    def test_notes_mention_baa(self):
        assert "BAA" in ClaudeCodeAdapter.capabilities.notes


# ---------------------------------------------------------------------------
# OpenAIAgentsAdapter compliance
# ---------------------------------------------------------------------------


class TestOpenAIAgentsAdapterCompliance:
    def test_has_capabilities_attribute(self):
        assert hasattr(OpenAIAgentsAdapter, "capabilities")

    def test_capabilities_is_adapter_capabilities_instance(self):
        assert isinstance(OpenAIAgentsAdapter.capabilities, AdapterCapabilities)

    def test_clears_internal(self):
        assert OpenAIAgentsAdapter.capabilities.clears(DataClassification.INTERNAL)

    def test_clears_sensitive(self):
        assert OpenAIAgentsAdapter.capabilities.clears(DataClassification.SENSITIVE)

    def test_clears_phi(self):
        # Default backend (plain OpenAI API) has no BAA — PHI not cleared by default
        assert not OpenAIAgentsAdapter.capabilities.clears(DataClassification.PHI)

    def test_clears_regulated(self):
        # Default backend has no PCI-DSS cert — REGULATED not cleared by default
        assert not OpenAIAgentsAdapter.capabilities.clears(DataClassification.REGULATED)

    def test_notes_mention_azure(self):
        assert "Azure" in OpenAIAgentsAdapter.capabilities.notes

    def test_notes_mention_baa(self):
        assert "BAA" in OpenAIAgentsAdapter.capabilities.notes

    def test_capabilities_accessible_on_instance(self):
        adapter = OpenAIAgentsAdapter()
        assert adapter.capabilities is OpenAIAgentsAdapter.capabilities


# ---------------------------------------------------------------------------
# GeminiCliAdapter compliance
# ---------------------------------------------------------------------------


class TestGeminiCliAdapterCompliance:
    def test_has_capabilities_attribute(self):
        assert hasattr(GeminiCliAdapter, "capabilities")

    def test_clears_internal(self):
        assert GeminiCliAdapter.capabilities.clears(DataClassification.INTERNAL)

    def test_clears_sensitive(self):
        assert GeminiCliAdapter.capabilities.clears(DataClassification.SENSITIVE)

    def test_does_not_clear_phi_by_default(self):
        assert not GeminiCliAdapter.capabilities.clears(DataClassification.PHI)

    def test_does_not_clear_regulated_by_default(self):
        assert not GeminiCliAdapter.capabilities.clears(DataClassification.REGULATED)


# ---------------------------------------------------------------------------
# GeminiApiAdapter compliance
# ---------------------------------------------------------------------------


class TestGeminiApiAdapterCompliance:
    def test_has_capabilities_attribute(self):
        assert hasattr(GeminiApiAdapter, "capabilities")

    def test_clears_internal(self):
        assert GeminiApiAdapter.capabilities.clears(DataClassification.INTERNAL)

    def test_clears_sensitive(self):
        assert GeminiApiAdapter.capabilities.clears(DataClassification.SENSITIVE)

    def test_does_not_clear_phi_by_default(self):
        assert not GeminiApiAdapter.capabilities.clears(DataClassification.PHI)


# ---------------------------------------------------------------------------
# Task 4.2 — backward compatibility
# ---------------------------------------------------------------------------


class TestBackwardCompatibility:
    """Adding .capabilities must not break any existing adapter behaviour."""

    def test_claude_code_register_still_works(self, tmp_path):
        """ClaudeCodeAdapter.register() is unaffected by the new capabilities attr."""

        src = tmp_path / "my-skill" / "SKILL.md"
        src.parent.mkdir()
        src.write_text("---\nname: my-skill\ndescription: A skill.\n---\nbody\n")

        from otaman_adapters import load_skill

        skill = load_skill(src)
        results = ClaudeCodeAdapter().register([skill], tmp_path / "out")
        assert results[0].registered is True

    def test_openai_agents_register_still_works(self, tmp_path):
        src = tmp_path / "my-skill.md"
        src.write_text("---\nname: my-skill\ndescription: A skill.\n---\nbody\n")

        from otaman_adapters import load_skill

        skill = load_skill(src)
        results = OpenAIAgentsAdapter().register([skill], tmp_path / "out")
        assert results[0].registered is True

    def test_capabilities_is_class_level_not_instance_level(self):
        """capabilities is declared on the class, not created per-instance."""
        a1 = ClaudeCodeAdapter()
        a2 = ClaudeCodeAdapter()
        assert a1.capabilities is a2.capabilities
        assert a1.capabilities is ClaudeCodeAdapter.capabilities

    def test_existing_protocol_still_satisfied(self):
        from otaman_adapters import SkillAdapter

        assert isinstance(ClaudeCodeAdapter(), SkillAdapter)
        assert isinstance(OpenAIAgentsAdapter(), SkillAdapter)


# ---------------------------------------------------------------------------
# Compliance-vocabulary seam — routing-compliance-intersection 3.1
# ---------------------------------------------------------------------------


class TestComplianceVocabularySeam:
    """The spelling contract three repos assert against.

    `routing-compliance-intersection` design D2 rules that this module owns the
    compliance vocabulary and that every consumer — the `routing-policy`
    capability spec, the otaman-router research documents, and the router
    engine when it exists — asserts against the field defined HERE rather than
    keeping a local copy.

    The tests above lock the enum's *values* and `clears()` behaviour.  These
    lock the *names*, which is what a consumer actually greps for.  Three
    spellings for this one concept were in simultaneous use when the seam was
    ruled (spec `compliance`, research doc `allowed_classifications`, rule-1
    input table `compliance_clearances`), so a rename here is a cross-repo
    contract break and must fail locally first.
    """

    CANONICAL_FIELD = "compliance"
    DRIFT_SPELLINGS = ("allowed_classifications", "compliance_clearances")

    def test_canonical_field_name_is_compliance(self):
        from dataclasses import fields

        names = {f.name for f in fields(AdapterCapabilities)}
        assert self.CANONICAL_FIELD in names, (
            f"AdapterCapabilities must expose a field named "
            f"'{self.CANONICAL_FIELD}' — consumers in otaman-specs and "
            f"otaman-router assert against this name (design D2). Found: {names}"
        )

    def test_drift_spellings_are_not_defined(self):
        from dataclasses import fields

        names = {f.name for f in fields(AdapterCapabilities)}
        for drift in self.DRIFT_SPELLINGS:
            assert drift not in names, (
                f"'{drift}' is a known drift spelling from the router research "
                f"docs, corrected to '{self.CANONICAL_FIELD}' by design D2. "
                f"Defining it here re-opens the divergence the seam closes."
            )

    def test_canonical_classification_wire_values(self):
        """The strings consumers match on, pinned independently of member names."""
        assert [dc.value for dc in DataClassification] == [
            "internal",
            "sensitive",
            "pii",
            "phi",
            "regulated",
        ]

    def test_vocabulary_is_defined_here_not_imported_from_core(self):
        """D2: there is no otaman_core.routing to re-export from.

        If core ever publishes one, this test failing is the intended signal to
        make that a deliberate contract change rather than a silent re-point.
        """
        import otaman_adapters.capabilities as caps

        assert AdapterCapabilities.__module__ == caps.__name__
        assert DataClassification.__module__ == caps.__name__


# ---------------------------------------------------------------------------
# Interim duplication lock — routing-compliance-intersection design D2b
# ---------------------------------------------------------------------------


class TestInterimVocabularyDuplicationLock:
    """`DataClassification` exists in TWO repos right now, on purpose.

    Design D2b (2026-12-25) holds the migration to `otaman_core.routing` until
    after v0.5.25, because core publishes the module but no consumer can import
    it: core has no publish workflow, its newest tag predates the module, and
    PyPI 404s. The ruling is explicit that the half-landed state is the
    dangerous one — two definitions of the type that gates PHI routing, with
    nothing asserting they agree, is the defect this change exists to remove —
    and so requires this lock for as long as both definitions exist.

    Deleted, not relaxed, when the migration lands: at that point there is one
    definition and nothing to compare.

    Why a scoped `sys.path` insert rather than a pytest `pythonpath` entry:
    putting core on the path globally makes `otaman_adapters.easy8`'s
    ImportError fallback resolve to core's real pm_sync types, which turns 23
    unrelated tests red (core-agent, measured 20261225T164355). Importing here,
    after easy8 is already bound, locks the vocabulary without dragging in the
    stand-in migration that D2b holds.
    """

    @staticmethod
    def _core_routing():
        """Import `otaman_core.routing` without putting core on the global path."""
        import os
        import pathlib
        import sys

        candidates = [
            os.environ.get("OTAMAN_CORE_SRC"),
            "../otaman-core/src",  # dev fleet sibling layout
            "otaman-core/src",  # CI, same path the changelog gate checks it out to
        ]
        for cand in candidates:
            if not cand:
                continue
            src = pathlib.Path(cand)
            if (src / "otaman_core" / "routing.py").exists():
                resolved = str(src.resolve())
                if resolved not in sys.path:
                    sys.path.insert(0, resolved)
                from otaman_core.routing import DataClassification

                return DataClassification
        raise AssertionError(
            "D2b interim lock could NOT RUN: otaman_core.routing was not found. "
            f"Looked in: {[c for c in candidates if c]}. A lock that does not "
            "execute is the unguarded duplicate it was added to prevent — set "
            "OTAMAN_CORE_SRC or provide a sibling otaman-core checkout rather "
            "than skipping this test."
        )

    def test_members_and_values_match_core_exactly(self):
        core_dc = self._core_routing()
        mine = [(m.name, m.value) for m in DataClassification]
        theirs = [(m.name, m.value) for m in core_dc]
        assert mine == theirs, (
            "DataClassification has DRIFTED from otaman_core.routing while both "
            "definitions exist (design D2b). This gates PHI routing — reconcile "
            f"before merging.\n  adapters: {mine}\n  core:     {theirs}"
        )

    def test_easy8_still_uses_its_standins(self):
        """The lock must not have globally exposed core to the rest of the suite.

        If this fails, importing core leaked into easy8 and the 23 drifted
        stand-in failures D2b defers are about to appear for an unrelated reason.
        """
        self._core_routing()
        import otaman_adapters.easy8 as e8

        assert e8.PmIssue.__module__ == "otaman_adapters.easy8"

    # -- the property rule 1 actually depends on -----------------------------
    #
    # Name/value equality above is necessary but NOT sufficient. router-agent
    # measured the window from the consuming side (20261225T192027): across the
    # two classes `isinstance` does NOT cross and identity does NOT cross, yet
    # membership DOES — because both are `str` enums, so `in` falls back to
    # string equality. Rule 1 is specified as a membership test
    # (`task_classification in adapter.capabilities.compliance`), so it works
    # across the window today by exactly that mechanism.
    #
    # Their words for it: "accidental correctness that stops being correct the
    # moment anything tightens to isinstance or either side stops being a str
    # enum." Both of those are one small edit away — core's declaration carries
    # `# noqa: UP042`, and ruff's suggested fix for UP042 is a different base
    # class. So the lock asserts the mechanism, not just the members.

    def test_both_enums_remain_str_backed(self):
        core_dc = self._core_routing()
        for label, enum_cls in (("adapters", DataClassification), ("core", core_dc)):
            assert issubclass(enum_cls, str), (
                f"{label}'s DataClassification is no longer a `str` enum. While "
                "two definitions exist, cross-repo membership relies on string "
                "equality: rule 1 compares a core-typed classification against "
                "this repo's compliance tuple. Dropping `str` (e.g. 'fixing' "
                "UP042 to a non-str base) breaks PHI clearance silently — the "
                "members still match, and every equality assertion still passes."
            )
            # issubclass(..., str) is True for StrEnum too, so it alone does not
            # catch a switch to it. core-agent's assertion (20261225T192123),
            # adopted here: StrEnum changes __str__ to the bare value, which is
            # a wire-format change even though membership still crosses.
            assert str(enum_cls.PHI) == "DataClassification.PHI", (
                f"{label}'s DataClassification looks like a StrEnum: str() "
                f"returned {str(enum_cls.PHI)!r} rather than 'DataClassification.PHI'. "
                "Membership still crosses, so every other assertion here passes, "
                "but str()/f-string rendering of a classification changed — "
                "check anything that serialises one before accepting this."
            )

    def test_cross_class_membership_matches_same_class_membership(self):
        """A core-typed classification must resolve against an adapters-typed tuple."""
        core_dc = self._core_routing()
        caps = AdapterCapabilities.for_levels(
            DataClassification.INTERNAL,
            DataClassification.SENSITIVE,
        )
        # cleared tiers must be seen as cleared when named by core's enum
        assert core_dc.SENSITIVE in caps.compliance
        assert caps.clears(core_dc.SENSITIVE) is True
        # and uncleared tiers must stay refused — the direction that matters
        assert core_dc.PHI not in caps.compliance
        assert caps.clears(core_dc.PHI) is False
