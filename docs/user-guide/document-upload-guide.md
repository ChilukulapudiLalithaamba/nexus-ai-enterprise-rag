# Document upload guide

## Upload a file

1. Open **Documents**.
2. Choose a file: PDF, DOCX, TXT, MD, CSV, HTML, XLSX or PPTX, up to 25 MB.
3. Add a title if the filename is not descriptive.
4. Select **Upload and index**.
5. Watch the status badge.

## Status meanings

| Status | Meaning |
| --- | --- |
| `uploaded` | Stored, waiting for processing |
| `processing` | Extraction or indexing is running |
| `extracted` | Text extracted, chunks stored |
| `indexed` | Embeddings stored |
| `failed` | Processing failed; read the job error |

## Document detail

Select the document title to see metadata, versions, download, restore and
chunks.

## Common failures

* Unsupported extension or content: `415`.
* File above `MAX_UPLOAD_BYTES`: `413`.
* Scanned PDF with no text: enable OCR or upload a text version.
* Very short file: below `MIN_CHUNK_CHARS`, the document produces no chunks and
  fails by design.

## Related

* [Document upload feature](../features/document-upload.md)
* [Ingestion workflow](../workflows/document-ingestion-workflow.md)
