# Agent architecture

## Graph

```mermaid
flowchart LR
    S["supervisor / planner"] --> P["plan"]
    P --> R["research"]
    R --> A["analysis"]
    A --> C["citation verification"]
    C --> V["critic"]
    V -->|sufficient| F["synthesis"]
    V -->|insufficient| R
    V -->|risk policy| H["human approval"]
    H -->|approved| F
    H -->|rejected| X["terminated"]
    F --> D["done"]
```

## Bounds

| Limit | Setting |
| --- | --- |
| Graph nodes | `AGENT_MAX_STEPS` (12) |
| Extra retrieval rounds | `AGENT_MAX_ITERATIONS` (2) |
| Planned subtasks | `AGENT_MAX_SUBTASKS` (4) |
| Evidence items | `AGENT_MAX_EVIDENCE` (8) |
| Wall clock | `AGENT_EXECUTION_TIMEOUT_SECONDS` (180) |

## State and persistence

Each execution row stores question, status, plan, result, risk level, action type,
step counts and error. `agent_steps` stores a replayable trace: node, agent,
status, timings, input/output summaries, retrieval refs and retry count. Prompts
and document text are not stored in the trace.

## Runtime

The default runtime is an in-process graph. `ORCHESTRATOR_PREFER_LANGGRAPH=true`
selects the LangGraph runtime when the optional dependency is installed;
otherwise the service falls back to the deterministic graph.

## Failure handling

Provider failures degrade to a fallback synthesis with a warning. Retries are
bounded and counted. A failed execution keeps its error, status and trace so it
can be inspected.

## Related

* [Multi-agent deep dive](multi-agent-research.md)
* [Research workflow](../workflows/agent-research-workflow.md)
* [Approval workflow](../workflows/approval-workflow.md)
