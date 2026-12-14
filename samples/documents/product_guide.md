# NEXUS AI Product Guide (synthetic)

This guide describes the fictional demo deployment used in documentation.

## Editions

| Edition | Users | Workspaces | Support |
| --- | --- | --- | --- |
| Team | up to 25 | 3 | business hours |
| Business | up to 250 | 20 | 12x5 |
| Enterprise | unlimited | unlimited | 24x7 with a named contact |

## Document limits

A single upload may not exceed 25 MB. The default batch endpoint accepts up to 20
files. Supported formats are PDF, DOCX, TXT, MD, CSV, HTML, XLSX and PPTX.

## Answer behaviour

Answers use only documents in the selected workspace. Every claim must carry a
citation. If evidence is missing, the product says it cannot answer instead of
guessing.

## Approval

Agent results with a high risk level require review. Reviewers can approve,
reject or request a revision. The default approval expiry is 24 hours.

## Known product limits

Optical character recognition is disabled by default. Real language-model answers
need a configured model provider. The default provider produces extractive
answers that quote the sources.
