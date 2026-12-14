# Feedback

## 1. Purpose

Collect a simple quality signal from users.

## 2. User access

`chat:execute` submits; `agent:read` reads summaries and `evaluation:read` reads quality data.

## 3. Where to find it

Thumbs under a chat answer; analytics page summary.

## 4. Frontend implementation

Chat answer feedback buttons; analytics page uses `feedbackSummary`.

## 5. Backend implementation

`app/api/v1/feedback.py`, `retrieval_quality.py`.

## 6. Database implementation

`answer_feedback`, `retrieval_feedback`.

## 7. API integration

`POST /feedback`, `GET /feedback/summary`, `POST /retrieval/feedback`, `GET /retrieval/quality`, `GET /retrieval/feedback/export`.

## 8. Workflow

Rating → stored with tenant and target → summary aggregation.

## 9. Inputs and outputs

Body `{"target_type":"rag_answer","target_id":"...","rating":"helpful"}`.

## 10. Dependencies

Feedback service.

## 11. How to use

Select **Helpful** or **Not helpful** under an answer.

## 12. Error handling

`422` for an unknown rating; `404` for a target outside the workspace.

## 13. Security

Feedback is tenant-scoped; the quality export removes tenant identifiers.

## 14. Testing

`tests/integration/test_retrieval_quality.py`, `tests/integration/test_phase7_evaluators.py`-style API tests in the suite.

## 15. Limitations

No free-text analysis or automatic re-training loop.

## Related

* [Evaluation framework](evaluation-framework.md)
* [Observability](observability.md)
