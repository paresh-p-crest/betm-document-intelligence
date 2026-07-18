# Tech Stack — Plain-English Guide

What each piece of this project actually is, in one sentence, and why we
picked it. Meant to be read once and explained out loud, no technical
background required.

## AWS Services (the "real infrastructure")

**Amazon S3** — a file storage bucket in the cloud. This is where every
downloaded document (PDFs, Word docs, the zip files, the audio file) lives
in its original, untouched form. We chose it because it's the standard,
cheapest way to store files on AWS, and it's what the client's own
proposal already called for.

**Amazon S3 Vectors** — a search index built specifically for "meaning
search" instead of keyword search (see Titan Embeddings below for what
that means). We chose this over the more common option, Amazon OpenSearch,
for one practical reason: it needs no server to set up or manage at all —
you just start writing to it — which matters for a demo built in days, not
weeks. OpenSearch is still the right choice to formally evaluate if this
becomes the real 5-week project, since that's what the client's original
proposal specified.

**Amazon Bedrock** — Amazon's "one door into many AI models" service. Instead
of managing our own AI servers, we rent access to models by the call. We use
it for two different jobs, described below (Titan Embeddings and Claude).
Chosen because it's AWS-native, keeps all our data inside the client's own
AWS account, and gives access to Anthropic's Claude models without a
separate vendor relationship.

**Titan Embed Text v2** (a model inside Bedrock) — converts a chunk of
document text, or a user's question, into a list of numbers that captures
its *meaning*. Two pieces of text about the same topic end up with similar
numbers, even if they don't share any exact words — that's what makes
"search by meaning" possible. We use version 2 specifically (not v1)
because it's Amazon's current-generation model, is cheaper to run, and
lets us choose a smaller, faster output size.

**Claude (Sonnet 4.5, via Bedrock)** — the AI model that actually reads the
retrieved document excerpts and writes the answer in plain English, with
citations. Chosen because Claude is what the client already uses and
trusts, and Bedrock lets us use it without sending any data outside AWS.

**Amazon Textract** — reads text out of a scanned or photographed document
page (one that's really just an image, with no selectable text). We
specifically avoided Amazon Rekognition, a similarly-named AWS service,
because Rekognition is built for recognizing objects/faces in photos, not
for reading document text — Textract is the purpose-built tool for that
job.

**Amazon Transcribe** — converts spoken audio into a written transcript,
with a timestamp for every segment. Used on the one audio file we have (a
recorded bidder information webcast), so its content is searchable and
answerable just like any other document, citing a timestamp instead of a
page number.

## Python Libraries (the "glue code" tools)

**requests** — fetches web pages and downloads files over the internet.
The standard, simplest tool in Python for "go get this URL."

**BeautifulSoup + lxml** — reads a webpage's raw HTML and finds the actual
document links buried inside it. BeautifulSoup is the standard tool for
this in Python; lxml is the fast engine that does the actual parsing
underneath it.

**python-dotenv** — reads configuration (AWS region, bucket names,
credentials) from a local `.env` file instead of it being typed directly
into the code. This is a security/hygiene practice: it keeps secrets out
of the codebase and makes it obvious what needs to be set up to run the
project elsewhere.

**boto3** — AWS's official Python toolkit; every single call to S3, S3
Vectors, Bedrock, Textract, and Transcribe goes through this one library.
It's the standard, only real option for talking to AWS from Python.

**PyMuPDF (imported as `fitz`)** — opens PDF files, pulls out the text on
each page, and can also convert a page into an image (needed to hand a
scanned page to Textract for OCR). Chosen because it does both jobs — text
extraction and image conversion — in one lightweight library instead of
needing two separate tools.

**python-docx** — opens Microsoft Word (.docx) files and reads their text,
paragraph by paragraph. The standard library for this file type in Python.

**python-pptx** — same idea as python-docx, for PowerPoint (.pptx) slides.
Included for completeness even though none of our current real documents
are PowerPoint files.

**openpyxl** — opens Excel (.xlsx) files and reads their rows. Included for
completeness even though none of our current real documents are Excel
files.

**Streamlit** — turns a plain Python script into a working web page with a
chat box, with almost no extra code. Chosen specifically because it needed
no separate frontend/backend build for a demo — one file, one command
(`streamlit run app.py`), and there's a working chat page.
