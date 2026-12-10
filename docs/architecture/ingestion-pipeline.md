# Document ingestion

```mermaid
flowchart TB
    A["Upload<br/>(multipart)"] --> B["Validation<br/>extension · size · magic bytes · sha256"]
    B --> C{"Duplicate in workspace?"}
    C -->|yes| D["Return existing document<br/>duplicate=true"]
    C -->|no| E["File storage<br/>atomic local write"]
    E --> F["Document + version rows"]
    F --> G["Ingestion job<br/>pending"]
    G --> H["Extraction<br/>PDF · DOCX · TXT/MD · CSV · HTML"]
    H --> I["Cleaning<br/>whitespace · page numbers · control chars"]
    I --> J["Chunking<br/>sentence aware, overlap"]
    J --> K["Metadata<br/>page · section · tokens · provider"]
    K --> L["Embedding<br/>batches of 32"]
    L --> M["Indexing<br/>replace chunks for version"]
    M --> N["Document status: indexed<br/>job: succeeded + stats"]
    H -.->|"error"| X["Job: failed<br/>error_message · attempts"]
    L -.->|"error"| X
```

## Extraction status (honest)

| Format | Implemented | Tested | Notes |
| --- | --- | --- | --- |
| PDF | Yes (PyMuPDF) | Yes (generated PDF) | Text layer only; scanned pages need OCR |
| DOCX | Yes (python-docx) | Yes (generated DOCX) | Paragraphs, headings, tables |
| TXT / MD | Yes | Yes | UTF-8/UTF-16/CP1252 fallback |
| CSV | Yes (pandas) | Yes | Rows rendered as `column: value`, 100 rows per section |
| HTML | Yes (BeautifulSoup) | Yes | Scripts/styles removed, headings tracked |
| DOC, XLSX, PPTX, images | No | — | Not supported in v1 |

OCR is an abstraction (`OcrEngine`) with a Tesseract adapter that is **not
installed and not enabled**. `OCR_ENABLED=false` means scanned PDFs produce empty
pages, which are recorded in `stats.pages_without_text` and the job fails with
`no_extractable_text` if the document has no text at all.

## Chunking defaults

| Setting | Default | Rationale |
| --- | --- | --- |
| `CHUNK_SIZE` | 1000 characters | ~250 tokens; fits small CPU models |
| `CHUNK_OVERLAP` | 150 characters | Keeps sentence context across boundaries |
| `MIN_CHUNK_CHARS` | 80 | Avoids one-word chunks |
| `max_chunks_per_document` | 5000 | Guard against pathological inputs |

Chunks never span pages: page number provenance stays exact for citations.
Trailing chunks smaller than `MIN_CHUNK_CHARS` merge into the previous chunk when
the size budget allows.

## Job lifecycle

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> running: attempt 1
    running --> succeeded: chunks indexed
    running --> failed: extraction/embedding error
    failed --> running: retry (attempt < max_attempts)
    succeeded --> [*]
```

* One job per document version (unique constraint) — enqueueing twice is safe.
* `attempts` increments on every run, including retries.
* `max_attempts` defaults to 3; retries are explicit (`POST /ingestion/jobs/{id}/retry`)
  so a broken file cannot loop forever on a laptop.
* `stats` stores characters, chunks, tokens, extract/embed/total milliseconds,
  embedding provider and chunk settings.

## Background processing

`INGESTION_RUN_MODE=inline` (default) runs the pipeline inside the upload request:
deterministic, easy to test, no runaway CPU. `background` runs it as a single
asyncio task with a semaphore of 1. A worker queue is the next step for
multi-instance deployments.
