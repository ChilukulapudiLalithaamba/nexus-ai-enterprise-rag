# Support FAQ (synthetic)

## Why does an answer say "insufficient evidence"?

The workspace documents do not contain enough information. Upload a document
that covers the topic or ask a narrower question.

## Why did my document fail to process?

Common causes are an unsupported file type, a scanned PDF without a text layer,
or a file that is too short to produce a chunk. The job error names the reason.

## How long does ingestion take?

Small text files usually finish in under a second. Large PDFs take longer. Large
documents are split into chunks and embedded in batches.

## Can I use a real language model?

Yes, when Ollama or an OpenAI-compatible server is configured. The default
extractive provider needs no model. A suggested local model for a CPU laptop is
llama3.2:3b.

## How do I reset my password?

Use the forgot-password page. In development the reset token is returned on
screen because email delivery is not configured.

## Who approves agent results?

Reviewers with the approval permission, by default organization and workspace
administrators.
