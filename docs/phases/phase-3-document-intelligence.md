# Phase 3 — Document intelligence

## Objective

Turn uploads into reliable, versioned, searchable knowledge.

## Problem being solved

A stored file is not knowledge. The system must validate it, extract text,
split it in a way that keeps meaning, track versions and keep failures visible.

## Features implemented

* Upload with extension, size, MIME and file-signature checks.
* SHA-256 hashing and duplicate handling (`reject`, `reuse`, `version`).
* Text extraction for PDF, DOCX, TXT, MD, CSV, HTML, XLSX, PPTX.
* Chunking strategies: fixed, recursive, paragraph, sentence, heading, semantic,
  parent-child.
* Document versions, restore, change summary and reprocess.
* Ingestion jobs with attempts, retries and error messages.
* Archive, restore, soft delete, download.
* Document metadata and processing status.

## Architecture and components

`document_service` owns upload, storage and versions. `ingestion_service` owns
extraction, chunking, metadata and integrity checks. `embedding_service` writes
vectors after chunking.

## Backend implementation

Upload validates and stores the file, creates the document, version and job, and
runs the pipeline. The pipeline raises typed validation errors for empty,
unsupported or oversized content; the job records the failure. Only a successful
version becomes current.

## Frontend implementation

Documents page with upload, search, status badges, re-index, delete and download;
document detail with metadata, versions, restore and chunks.

## Database models and migrations

`documents`, `document_versions`, `document_chunks`, `ingestion_jobs`,
`ingestion_events`. Migrations `0002`–`0006` add columns used here.

## APIs involved

`/documents/*`, `/ingestion/*`, `/embeddings/*`.

## Security and permissions

`document:create`, `document:read`, `document:delete`, `document:ingest`.
Storage keys are server-generated, so user input cannot choose a path.

## Dependencies

PyMuPDF, python-docx, pandas, openpyxl, python-pptx, BeautifulSoup.

## User-facing functionality

Upload, status, versions, chunks, download, archive.

## Input and output

Input: multipart file plus optional title. Output: document, version and job ids
with status. Chunks expose ordinal, page, section and content.

## How the feature connects to later phases

Chunks are the unit that embeddings and retrieval operate on.

## How to run or test it

`python -m pytest tests/integration/test_documents_and_rag.py tests/integration/test_document_versions.py tests/unit/test_chunking_phase3.py -q`

## Verification status

Verified for TXT and the automated upload/version suite. OCR and legacy Office
formats were not executed.

## Known limitations

Scanned PDFs need OCR, which is disabled by default. A very short text can
produce no chunks and fail ingestion by design (`MIN_CHUNK_CHARS`).

## Related

* [Ingestion workflow](../workflows/document-ingestion-workflow.md)
* [Document upload feature](../features/document-upload.md)
* [Phase 4](phase-4-hybrid-retrieval.md)
