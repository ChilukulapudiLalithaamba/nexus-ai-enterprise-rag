# Document ingestion

```mermaid
flowchart TB
    A["Upload<br/>(multipart)"] --> B["Validation<br/>extension · size · magic bytes · sha256"]
    B --> C{"Duplicate hash<br/>in workspace?"}
    C -->|"reject"| C1["409 duplicate_document"]
    C -->|"reuse"| D["Return existing document<br/>duplicate=true"]
    C -->|"version"| E1["New version on the existing document"]
    C -->|"new"| E["File storage<br/>atomic local write"]
    E --> F["Document + version rows"]
    E1 --> F
    F --> G["Ingestion job<br/>pending"]
    G --> H["Extraction<br/>PDF · DOCX · TXT/MD · CSV · HTML · XLSX · PPTX · JSON"]
    H --> I["Cleaning<br/>whitespace · page numbers · control chars"]
    I --> J["Chunking<br/>fixed · recursive · paragraph · sentence<br/>heading · semantic · parent_child"]
    J --> K["Metadata<br/>original · extracted · system"]
    K --> L["Integrity validation<br/>coverage · ordinals · ids · ownership"]
    L --> M{"Errors?"}
    M -->|"yes"| X["Job: failed<br/>previous version stays current"]
    M -->|"no"| N["Change detection<br/>vs last successful version"]
    N --> O["Embedding<br/>batches of 32"]
    O --> P["Indexing<br/>parents first, then children"]
    P --> Q["Document status: extracted<br/>version current · job succeeded"]
```

## Extraction status (honest)

| Format | Implemented | Tested | Notes |
| --- | --- | --- | --- |
| PDF | Yes (PyMuPDF) | Yes (generated PDF) | Text layer only; scanned pages need OCR |
| DOCX | Yes (python-docx) | Yes (generated DOCX) | Paragraphs, headings, tables, core properties |
| TXT / MD | Yes | Yes | UTF-8/UTF-16/CP1252 fallback |
| CSV | Yes (pandas) | Yes | Rows rendered as `column: value`, 100 rows per section |
| HTML | Yes (BeautifulSoup) | Yes | Scripts/styles removed, headings tracked |
| DOC, images | No | — | Not supported in v1 |
| XLSX | Yes (openpyxl) | Yes (generated workbook) | Sheet names, rows and cell values |
| PPTX | Yes (python-pptx) | Yes (generated deck) | Slide numbers, text and notes |
| JSON | Yes (standard library) | Yes (generated JSON) | Flattened key/value extraction |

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
| `CHUNK_MAX_CHARS` | 8000 | Hard upper bound per chunk |
| `CHUNKING_STRATEGY` | `sentence` | Good default for prose |
| `MAX_CHUNKS_PER_DOCUMENT` | 5000 | Guard against pathological inputs |

Chunks never span pages: page number provenance stays exact for citations.
Empty chunks are dropped. Chunk ids are deterministic (SHA-256 of document,
version, index, parent and content), so reprocessing the same input twice
produces the same ids.

### Strategies

* `fixed` — window of `CHUNK_SIZE` characters with `CHUNK_OVERLAP`.
* `recursive` — separator hierarchy `\n\n`, `\n`, `. `, ` `, then hard split.
* `paragraph` — one chunk per paragraph; oversized paragraphs are split.
* `sentence` — sentences packed into windows of `CHUNK_SIZE`.
* `heading` — markdown/`ALL CAPS`/numbered headings become section boundaries.
* `semantic` — interface only, no embeddings; falls back to paragraph packing.
* `parent_child` — parent chunks for context, child chunks for retrieval.

## Parent-child structure

```mermaid
flowchart TB
    D["Document version"] --> P1["Parent chunk<br/>is_parent = true<br/>block_type = parent"]
    D --> P2["Parent chunk<br/>is_parent = true"]
    P1 --> C1["Child chunk<br/>parent_chunk_id = P1<br/>is_parent = false"]
    P1 --> C2["Child chunk<br/>parent_chunk_id = P1"]
    P2 --> C3["Child chunk<br/>parent_chunk_id = P2"]
    C1 --> E1["Embedding + ordinal + checksum"]
    C2 --> E2["Embedding + ordinal + checksum"]
    C3 --> E3["Embedding + ordinal + checksum"]
```

Parents are inserted first so their database UUIDs exist; children then get
`parent_chunk_id` set to the matching UUID. The string `chunk_id` stays on the
row for stable, cross-version identity.

## Version lifecycle

```mermaid
stateDiagram-v2
    [*] --> uploaded: first upload (v1)
    uploaded --> extracting: job starts
    extracting --> extracted: chunks stored, v1 current
    extracted --> extracting: new version uploaded (v2, not current yet)
    extracting --> extracted: v2 succeeds, becomes current
    extracted --> extracted: v2 fails, v1 stays current
    extracted --> queued: reprocess / restore
    queued --> extracting
    extracted --> archived: archive
    archived --> extracted: restore
    extracted --> deleted: delete (soft + chunks removed)
    archived --> deleted
```

Rules:

* Versions are append-only. A restore creates a **new** version that references
  the old one through `restored_from_version_id`; old rows never change.
* A failed run marks the job failed and the version `is_current = false`. The
  document returns to the last version with `ingested_at != null`.
* Delete soft-deletes the document, hard-deletes its chunk rows and removes the
  stored files after the transaction commits.
* Archived documents are excluded from retrieval.

## Metadata groups

| Group | Source | Examples |
| --- | --- | --- |
| `original` | Properties inside the uploaded file | title, author, subject, keywords, created_at, language, sha256 |
| `extracted` | Content analysis | page_count, section_count, headings, table_count, language, chunk_count |
| `system` | Platform bookkeeping | parser_version, processing_timestamp, duration, chunking strategy and sizes, version_number |

Missing properties are omitted. The platform never fills a title, author or date
that the file does not contain.

## Job lifecycle

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> running: attempt 1
    running --> succeeded: chunks indexed
    running --> failed: extraction/embedding/integrity error
    failed --> running: retry (attempt < max_attempts)
    succeeded --> running: reprocess (force)
    succeeded --> [*]
```

* One job per document version (unique constraint) — enqueueing twice is safe.
* `attempts` increments on every run. `REPROCESS` resets a succeeded job.
* `stats` stores characters, chunks, tokens, extract/chunk/embed/total
  milliseconds, parser version, chunk settings, integrity report and change
  summary.
* Integrity errors stop the run. Warnings (duplicate content, low coverage,
  oversized chunks) are stored in `stats.integrity.warnings` and do not block.

## Background processing

`INGESTION_RUN_MODE=inline` (default) runs the pipeline inside the upload request:
deterministic, easy to test, no runaway CPU. `background` runs it as a single
asyncio task with a semaphore of 1. A worker queue is the next step for
multi-instance deployments.
