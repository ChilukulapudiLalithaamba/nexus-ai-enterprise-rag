# Agent orchestration

## 1. Purpose

Answer questions that need planning, comparison and verification.

## 2. User access

`agent:run` starts and cancels; `agent:read` inspects.

## 3. Where to find it

**Research & agents** (`/research`).

## 4. Frontend implementation

Question form, execution list, detail with result, verification status and step trace.

## 5. Backend implementation

`agent_service/application/graph.py` and `agents.py`; optional LangGraph runtime.

## 6. Database implementation

`agent_executions`, `agent_steps`, `agent_checkpoints`.

## 7. API integration

`POST /agents/research`, `GET /agents/executions`, `GET /agents/executions/{id}`, `POST /agents/executions/{id}/cancel`, `GET .../trace`.

## 8. Workflow

Plan → research → analysis → citation verification → critic → synthesis, with bounds and retries.

## 9. Inputs and outputs

Input `{"question":"...","top_k":6,"max_subtasks":4}`. Output: execution with plan, result, claims, citations, confidence and trace.

## 10. Dependencies

Retrieval, generation, provider; LangGraph optional.

## 11. How to use

1. Open **Research & agents**. 2. Enter a task. 3. Select **Run research**. 4. Open the execution to read the trace.

## 12. Error handling

Bounded failure keeps status `failed` with an error; provider failure falls back to extractive synthesis.

## 13. Security

Runs are tenant- and workspace-scoped; execution ids from other tenants return `404`.

## 14. Testing

`tests/unit/test_agents_graph.py`, `tests/integration/test_agents_api.py`. Verified live: 5-step trace.

## 15. Limitations

Real LLM output and LangGraph were not executed.

## Related

* [Agent architecture](../architecture/agent-architecture.md)
* [Research workflow](../workflows/agent-research-workflow.md)
