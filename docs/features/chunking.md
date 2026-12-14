# Chunking

## 1. Purpose

Create units that are small enough for retrieval and large enough to keep meaning.

## 2. User access

Internal; settings controlled by administrators through environment and reprocess options.

## 3. Where to find it

Automatic during ingestion; chunk list on document detail.

## 4. Frontend implementation

Chunk list with ordinal, page and content.

## 5. Backend implementation

`ingestion_service/application/chunking.py` with strategies: fixed, recursive, paragraph, sentence, heading, semantic, parent-child.

## 6. Database implementation

`document_chunks` (ordinal, chunk_index, content, token_count, page, section, checksum, parent id).

## 7. API integration

`GET /documents/{id}/chunks?limit=100&offset=0`; reprocess options on `POST /documents/{id}/reprocess`.

## 8. Workflow

Sections → strategy → chunks → integrity validation → limit check → persisted.

## 9. Inputs and outputs

Output: chunks with content and offsets; per-document cap `MAX_CHUNKS_PER_DOCUMENT`.

## 10. Dependencies

Chunking module and token counter.

## 11. How to use

Tune `CHUNK_SIZE`, `CHUNK_OVERLAP` and `MIN_CHUNK_CHARS`, or send overrides when reprocessing.

## 12. Error handling

`no_chunks_produced` when all fragments are below the minimum; `too_many_chunks` above the cap.

## 13. Security

Chunks inherit the document tenant and workspace.

## 14. Testing

`tests/unit/test_chunking_phase3.py`, `tests/integration/test_documents_and_rag.py`.

## 15. Limitations

A short single-line document below `MIN_CHUNK_CHARS` fails ingestion by design.

## Related

* [Embeddings](embeddings.md)
* [Ingestion pipeline](../architecture/ingestion-pipeline.md)
