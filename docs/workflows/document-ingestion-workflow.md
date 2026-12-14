# Document ingestion workflow

## Purpose

Explain every step between a file and searchable knowledge.

## Actors and permissions

`document:create`; `document:ingest` for retries.

## Preconditions

A workspace is selected and the API is running.

## Steps

1. Open **Documents** and choose a supported file.
2. Select **Upload and index**.
3. The API validates extension, size and signature and computes SHA-256.
4. The file is stored and a document, version and ingestion job are created.
5. Extraction produces sections; chunking produces chunks; metadata is built.
6. Embeddings are generated and the index records are written.
7. The document status becomes `indexed` or `extracted`.

## Internal flow

`document_service.upload` then the ingestion pipeline. Job states are
`pending → running → succeeded | failed`. A failed version never replaces the
current one. Retries increment `attempts` up to `max_attempts`.

## Expected result

The document appears with a status badge, chunk count and searchable content.

## Common errors

`415` unsupported type, `413` too large, `no_extractable_text`, `no_chunks_produced`, duplicate handling.

## Related

* [Document upload](../features/document-upload.md)
* [Chunking](../features/chunking.md)
