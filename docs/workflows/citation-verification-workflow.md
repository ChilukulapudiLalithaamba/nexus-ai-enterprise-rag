# Citation verification workflow

## Purpose

Keep stored answers honest after documents change.

## Actors and permissions

`chat:read` for verification; every reader sees the quotes.

## Preconditions

A stored answer with citations exists.

## Steps

1. Open the conversation and read the source cards.
2. Compare the quote with the claim.
3. Use `POST /chat/verify` for a stored message when needed.
4. The API re-reads the chunk and reports `verified`, `needs_revision` or `unverified`.

## Internal flow

The verifier looks up each cited chunk in the tenant, compares the
quote text and recomputes support. Missing or changed chunks mark the answer as
unverified rather than silently passing.

## Expected result

Each citation is either verified or flagged.

## Common errors

`404` for a message outside the caller's workspace; `409` when the conversation expired.

## Related

* [Citations and evidence](../features/citations-and-evidence.md)
* [Chat guide](../user-guide/chat-guide.md)
