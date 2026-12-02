"""Tests for the contracts prompts (stage3-contracts-v1, v2) in llm/prompts.py."""

from tc_detector.llm.prompts import PROMPTS, STAGE3_V1

PATTERNS = ("immutable-data-contracts", "versioned-api", "event-schema-versioning")


def test_contracts_prompts_are_registered():
    assert {"stage3-contracts-v1", "stage3-contracts-v2"} <= PROMPTS.keys()


def test_each_version_only_adds_to_the_one_before():
    """v1 extends stage3-v1 and v2 extends v1, so the shared prefix stays cacheable."""
    v1, v2 = PROMPTS["stage3-contracts-v1"], PROMPTS["stage3-contracts-v2"]
    assert v1.system.startswith(STAGE3_V1.system)
    assert v2.system.startswith(v1.system)
    assert v1.user_template == v2.user_template == STAGE3_V1.user_template


def test_v1_frames_every_pattern_but_gives_no_guidance():
    v1 = PROMPTS["stage3-contracts-v1"].system
    for pattern in PATTERNS:
        assert pattern in v1
    assert "Genuine TC" not in v1
    assert "What is NOT credit" not in v1


def test_v2_has_guidance_for_every_pattern_and_the_not_credit_step():
    added = PROMPTS["stage3-contracts-v2"].system.removeprefix(
        PROMPTS["stage3-contracts-v1"].system
    )
    for pattern in PATTERNS:
        assert f'Pattern "{pattern}"' in added
    assert added.count("- Genuine TC:") == len(PATTERNS)
    assert "What is NOT credit" in added
    assert "Only list tc_signals that appear in the code snippet" in added
