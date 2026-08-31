# Contributing

## Setup

```bash
git clone <this repo>
cd provenance-ai
pip install -r requirements.txt
pip install fastapi httpx pytest  # dev/test extras
```

## Running tests

```bash
pytest tests/ -v
```

## Running the demo

```bash
python cli.py demo
```

## Running the API service locally

```bash
uvicorn api.server:app --reload --port 8000
# then open http://localhost:8000 in a browser
```

Or via Docker:

```bash
docker compose up --build
```

## Project layout

See `ARCHITECTURE.md` for the full module breakdown and data flow.

## Areas that would most benefit from contributions

1. **Real C2PA in-file embedding** (JUMBF boxes) instead of the current
   `.c2pa.json` sidecar — see `provenance/manifest.py`.
2. **Training the tamper CNN on real data** (FaceForensics++, CASIA-v2)
   instead of the synthetic splice dataset in `training/`.
3. **Hardware-backed key storage** (TPM/secure-element) instead of the
   plaintext demo keyfiles in `keys.py`.
4. **A real PKI behind `DeviceRegistry`** — certificate issuance,
   OCSP-style revocation checking, short-lived device certs.

## Code style

Standard PEP 8, type hints on public functions, dataclasses for
structured records. Keep new modules under 300 lines where possible;
split further otherwise.
