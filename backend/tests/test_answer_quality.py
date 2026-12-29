"""Example figures must not pass as findings, and the critique must not raise confidence."""
import pytest

from app.core import hypothesis_testing, red_team, synthesis
from app.core.quant_router import run_quant_for_branch
from app.models.schemas import HypothesisFinding, IssueBranch, IssueTree, Recommendation

REAL_MARKET = {
    "total_population": 2_000_000,
    "addressable_pct": 0.5,
    "obtainable_pct": 0.1,
    "avg_revenue_per_user": 100,
}


def _branch(analysis_type="market_sizing"):
    return IssueBranch(id="b1", title="Market", hypothesis="It is big", analysis_type=analysis_type)


@pytest.mark.parametrize("analysis_type", ["market_sizing", "financial_analysis", "sensitivity"])
def test_default_inputs_are_marked_as_placeholders(analysis_type):
    assert run_quant_for_branch(_branch(analysis_type)).placeholder_inputs


def test_supplied_inputs_are_not_placeholders():
    assert run_quant_for_branch(_branch(), REAL_MARKET).placeholder_inputs == []
    partial = {k: v for k, v in REAL_MARKET.items() if k != "obtainable_pct"}
    assert run_quant_for_branch(_branch(), partial).placeholder_inputs == ["obtainable_pct"]


@pytest.mark.parametrize("params, figure, shown", [({}, "2,500,000,000", False), (REAL_MARKET, "200,000,000", True)])
def test_only_real_figures_reach_the_prompts(monkeypatch, params, figure, shown):
    prompts = []

    def fake_llm(prompt, **kwargs):
        prompts.append(prompt)
        return {"status": "inconclusive", "so_what": "S", "headline": "H", "confidence": 0.2}

    monkeypatch.setattr(hypothesis_testing, "retrieve_evidence", lambda query: [])
    monkeypatch.setattr(hypothesis_testing, "complete_json", fake_llm)
    monkeypatch.setattr(synthesis, "complete_json", fake_llm)

    quant = run_quant_for_branch(_branch(), params)
    assert figure in quant.narrative
    finding, _ = hypothesis_testing.test_hypothesis(_branch(), quant)
    synthesis.synthesize_recommendation(
        IssueTree(root_question="Q", restated_question="Q", branches=[_branch()]), [finding]
    )
    assert [figure in p for p in prompts] == [shown, shown]


@pytest.mark.parametrize("returned, expected", [(0.35, 0.15), (0.05, 0.05), (None, 0.15)])
def test_red_team_cannot_raise_confidence(monkeypatch, returned, expected):
    monkeypatch.setattr(
        red_team, "complete_json", lambda *a, **k: {"verdict": "weakened", "adjusted_confidence": returned}
    )
    critique = red_team.run_red_team_review(
        IssueTree(root_question="Q", restated_question="Q", branches=[_branch()]),
        [HypothesisFinding(branch_id="b1", branch_title="Market", status="inconclusive", so_what="S")],
        Recommendation(
            headline="H", executive_summary="E", supporting_points=[], risks_and_caveats=[], confidence=0.15
        ),
    )
    assert critique.adjusted_confidence == expected
