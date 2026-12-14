# Agent research workflow

## Purpose

Show how a complex question is decomposed and checked.

## Actors and permissions

`agent:run` starts; `agent:read` inspects.

## Preconditions

Documents are indexed; the user has agent permission.

## Steps

1. Open **Research & agents** and submit a task.
2. The supervisor plans bounded subtasks.
3. Research agents retrieve evidence for each subtask.
4. Analysis merges findings; citation verification checks claims.
5. The critic decides whether evidence is sufficient.
6. If policy requires review, the run pauses for approval.
7. Synthesis produces the result; the trace is stored.

## Internal flow

The graph is bounded by steps, iterations, subtasks and timeout. Each
node records a step row. Provider failures fall back to a deterministic synthesis
with a warning. A failed run keeps its error and trace.

## Expected result

An execution with plan, result, claims, citations, verification and trace.

## Common errors

`409 workspace_required`, timeout, `awaiting_approval`, `failed`, `cancelled`.

## Related

* [Agent orchestration](../features/agent-orchestration.md)
* [Agent architecture](../architecture/agent-architecture.md)
