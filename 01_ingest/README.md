# Stage 1: Ingestion (`01_ingest`)

This folder is reserved for the team member responsible for **Stage 1: Ingestion**.

## What to upload here (from your own GitHub account)
- `ingest.py` — reads the raw snapshots (GeoNames file, Overpass JSON, Wikipedia HTML) into one common table per source.

> **Tip:** To keep `python -m src.pipeline` runnable directly from the repository, also commit `ingest.py` under `src/ingest.py`.
