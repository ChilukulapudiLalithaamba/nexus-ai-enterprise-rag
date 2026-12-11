from evaluation_service.application.agent_evaluator import evaluate_agent_execution
from evaluation_service.application.citation_evaluator import evaluate_citations


def test_citation_evaluator() -> None:
    result = evaluate_citations(["c1", "x"], ["c1", "c2"])
    assert result.valid_citations == 1
    assert result.unsupported_citations == 1


def test_agent_evaluator() -> None:
    result = evaluate_agent_execution(
        {"status": "completed", "citations": ["a"], "evidence": [1, 2], "iterations": 1, "error": None}
    )
    assert result.completed is True
    assert result.evidence_count == 2
