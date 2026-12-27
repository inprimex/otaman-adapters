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

    def test_the_two_types_live_where_the_split_says_they_do(self):
        """D2b split the declaration from the vocabulary; lock both ends.

        This replaces `test_vocabulary_is_defined_here_not_imported_from_core`,
        which asserted the PRE-correction ruling. Its failure on 2026-12-25 was
        the intended signal that the move had happened — kept as a rename rather
        than a deletion so the inversion is visible in history.
        """
        import otaman_adapters.capabilities as caps

        assert AdapterCapabilities.__module__ == caps.__name__, (
            "AdapterCapabilities is the DECLARATION and stays canonical here "
            "(D2b). If this moved to core, the split has been undone."
        )
        assert DataClassification.__module__ == "otaman_core.routing", (
            "DataClassification is the VOCABULARY and is canonical in "
            "otaman_core.routing (D2b). A local definition reappearing here is "
            "the duplication the migration removed, in the type gating PHI."
        )
