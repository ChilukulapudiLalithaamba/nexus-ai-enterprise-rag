# Retrieval workflow

## Purpose

Show how dense and lexical results become one ranked list.

## Actors and permissions

`search:execute`.

## Preconditions

At least one indexed document exists in the workspace.

## Steps

1. The user enters a query on **Search** or asks in chat.
2. The retrieval service preprocesses the query.
3. Dense and lexical retrievers return candidate lists.
4. RRF fuses them; filters and diversification apply.
5. Optional parent expansion and reranking run.
6. Results return with scores, rank, explanation and timings.

## Internal flow

The engine validates the strategy, runs the retriever ports, applies
filters (`document_ids`, dates, MIME types, version policy) and records quality
events without query text.

## Expected result

Ranked passages with document metadata and scores.

## Common errors

`422` empty or unknown strategy; provider failure returns `503` or a warning with partial results.

## Related

* [Hybrid search](../features/hybrid-search.md)
* [Retrieval architecture](../architecture/hybrid-retrieval.md)
