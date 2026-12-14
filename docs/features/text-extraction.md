# Text extraction

## 1. Purpose

Turn a binary file into sections the pipeline can chunk.

## 2. User access

Internal; triggered by upload, visible through chunks.

## 3. Where to find it

Automatic during ingestion.

## 4. Frontend implementation

No separate screen; the result appears as chunks and status.

## 5. Backend implementation

`ingestion_service/infrastructure/extractors.py` selects an extractor by extension.

## 6. Database implementation

Extracted text is not stored separately; chunks store the derived content and metadata.

## 7. API integration

`GET /documents/{id}/chunks` exposes the result.

## 8. Workflow

Extension → extractor → sections with optional page and heading → integrity check.

## 9. Inputs and outputs

Input: bytes. Output: `ExtractedDocument` with sections, metadata and character count.

## 10. Dependencies

PyMuPDF, python-docx, pandas, openpyxl, python-pptx, BeautifulSoup.

## 11. How to use

Upload a supported file and open its detail page to read the chunks.

## 12. Error handling

`no_extractable_text` for scanned PDFs or empty files; empty DOCX raises `empty_document`.

## 13. Security

Parsers run on validated bytes; no user path is used.

## 14. Testing

`tests/unit/test_ingestion_units.py`, `tests/integration/test_documents_and_rag.py`.

## 15. Limitations

Legacy `.doc`, images and OCR are not enabled. XLSX/PPTX extractors exist but were not exercised in this environment.

## Related

* [Chunking](chunking.md)
* [Ingestion pipeline](../architecture/ingestion-pipeline.md)
