# Ingestion

`ingestion.py` reads PDFs from a local folder or Azure Blob, extracts text page by page (pdfminer, then pypdf, then OCR if `--ocr` is set), splits it into overlapping token chunks, embeds them with Azure OpenAI and uploads them to Azure AI Search. It creates the index (with vector and semantic config) if it does not exist.

```bash
python ingestion/ingestion.py --local ./data/pdfs
python ingestion/ingestion.py --prefix manuals/ --ocr     # from Blob
```

Chunk size, overlap and batch sizes can be changed with the `INGEST_*` variables in `.env`.
