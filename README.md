# Provenance — Post-Quantum Content Authenticity + AI Tamper Detection

A deployable, C2PA-inspired content provenance system: devices sign media
at the moment of capture using **ML-DSA-65** (FIPS 204 — the standardized
version of CRYSTALS-Dilithium), a trust registry decides which devices are
actually real, and a verifier combines the signature chain with an
AI-driven manipulation score into a graded trust verdict — exposed as a
Python library, a REST API, and a browser demo.

```bash
pip install -r requirements.txt
python cli.py demo
```

## What's in the box

| | |
|---|---|
| **Core library** (`provenance/`) | Capture signing, manifest schema, verification, tamper scoring |
| **Trust registry** (`provenance/registry.py`) | A mini CA — enroll/revoke device public keys, so trust isn't self-declared |
| **Edit chains** (`provenance/chain.py`) | Legitimate edits re-sign and link back to the parent manifest (C2PA "ingredients") |
| **Tamper detection** (`provenance/tamper_detector.py`) | Error Level Analysis + FFT artifact scoring (zero training data needed) + a trainable CNN slot |
| **Training pipeline** (`training/`) | Synthetic splice-dataset generator + a real, runnable training loop for the tamper CNN |
| **REST API** (`api/server.py`) | FastAPI service: register/revoke devices, sign captures, verify uploads |
| **Browser demo** (`webapp/index.html`) | Click-through UI served by the API — register a device, sign a photo, verify it |
| **Benchmarks** (`benchmarks/`) | ML-DSA-65 vs Ed25519 real speed/size numbers |
| **Docker / CI** | `Dockerfile` + `docker-compose.yml`, GitHub Actions running the full test suite on every push |

## Why this is more than a signature checker

A signature alone proves *"this exact byte sequence was signed by this
key"* — but that breaks on any edit at all, even a legitimate crop. Real
content provenance needs three things a bare signature doesn't give you,
and this repo builds all three:

1. **Capture-time signing** (`provenance/capture.py`) — hash the raw bytes,
   sign `(hash, timestamp, device_id)` with the device's ML-DSA-65 key.
2. **A trust registry** (`provenance/registry.py`) — a signature alone only
   proves *internal* consistency; nothing stops an attacker from
   generating a brand-new keypair and self-signing a manifest that
   *claims* to be device "newsroom-cam-01". The registry is the piece
   that closes that gap: only enrolled, non-revoked device keys are
   trusted, and a claimed device_id is checked against its *registered*
   key, not just the key embedded in the manifest itself.
3. **Graded verification** (`provenance/verify.py`) — five distinct
   verdicts (`valid_unmodified`, `valid_modified_low_risk`,
   `valid_modified_high_risk`, `signature_invalid`, `untrusted_device`,
   `no_manifest`) instead of a flat real/fake, because that's what a
   downstream consumer (newsroom editor, platform trust & safety team)
   actually needs to make a decision.

## Quickstart — library

```bash
python cli.py demo                 # self-contained: keygen, sign, verify, tamper, re-verify
python cli.py capture --image photo.jpg --device-id cam001 --keyfile device.json --registry registry.json
python cli.py verify --image photo.jpg --registry registry.json
python cli.py batch-verify --dir ./photos --registry registry.json
python cli.py edit --image edited.jpg --parent-image photo.jpg --editor-device-id photoshop-01 --editor-keyfile editor.json
python cli.py chain --image edited.jpg
```

## Quickstart — REST API + browser demo

```bash
uvicorn api.server:app --reload --port 8000
# open http://localhost:8000
```

or with Docker:

```bash
docker compose up --build
```

Endpoints: `POST /devices/register`, `POST /devices/{id}/revoke`,
`GET /devices`, `POST /capture`, `POST /verify`. Full request/response
shapes in `api/server.py`.

## Training the tamper classifier

```bash
python training/train_tamper_cnn.py --epochs 8 --n-samples 400 --out weights/tamper_cnn.pt
```

Runs against a synthetic splice-forgery dataset generated on the fly
(`training/synthetic_dataset.py`) — no external downloads needed to see
the training loop work end-to-end. Swap in FaceForensics++/CASIA-v2/your
own labeled data for production accuracy; the loop itself doesn't change.

## Benchmarks

```bash
python benchmarks/bench_signatures.py --n 100
```

Real, measured numbers comparing ML-DSA-65 (post-quantum) against
classical Ed25519 — sign/verify latency and key/signature size — so the
"why post-quantum" claim below is backed by data, not assertion.

## Why post-quantum (ML-DSA-65) instead of Ed25519/RSA

Content provenance manifests need to remain verifiable for years — a
photo signed today should still be provably authentic a decade from now.
Classical signatures (RSA, ECDSA, Ed25519) are vulnerable to future
quantum attacks (Shor's algorithm); ML-DSA is a NIST-standardized
lattice-based scheme designed to resist that. The trade-off is real and
measured in `benchmarks/`: larger keys/signatures and slower sign/verify
than Ed25519. Same primitive as the Dilithium work in a ZKP credential
system — same signature scheme, different application (capture
provenance vs. verifiable-credential selective disclosure).

## Testing

```bash
pytest tests/ -v
```

12 tests covering: unmodified/tampered verification, forged-manifest
rejection, missing-manifest handling, registered/unregistered/revoked
device trust, device-ID spoofing with a substituted key, edit-chain
linkage, and full API integration round-trips (register → capture →
verify → revoke → re-verify) via FastAPI's TestClient.

## Honest limitations / next steps

- **Sidecar manifest, not in-file embedding.** Real C2PA embeds the
  manifest inside the file (JUMBF box in JPEG/PNG/MP4). This repo uses a
  `.c2pa.json` sidecar for simplicity — swapping to real embedding (e.g.
  via `c2pa-python` bindings) is a natural v2, and nothing else in the
  architecture needs to change to support it.
- **Registry is a single JSON file, not a real PKI.** No certificate
  issuance, no OCSP, no distributed trust — `DeviceRegistry`'s
  `register`/`revoke`/`is_trusted` interface is the contract a real PKI
  service would sit behind.
- **Tamper detector is heuristic-first.** ELA + FFT scoring are real,
  established forensic techniques, but won't match a properly trained
  classifier's accuracy on real deepfakes. The training pipeline exists
  and runs — it just needs real labeled data instead of the synthetic
  splice generator to reach production accuracy.
- **No hardware root of trust in the demo.** Device secret keys are
  written to plaintext JSON files for the demo; production needs a
  secure element / TPM so the key never touches a general-purpose
  filesystem.

## Repo layout

```
provenance-ai/
  provenance/
    keys.py              # ML-DSA-65 device keypair gen/save/load
    manifest.py           # C2PA-style manifest schema
    capture.py             # capture-time hashing + signing
    registry.py             # trusted device registry / mini CA
    chain.py                 # edit-chain signing + lineage verification
    tamper_detector.py        # ELA + FFT heuristic scoring, CNN slot
    verify.py                  # signature + registry + tamper -> TrustVerdict
  api/
    server.py                   # FastAPI service
  webapp/
    index.html                   # browser demo UI
  training/
    synthetic_dataset.py          # splice-forgery dataset generator
    train_tamper_cnn.py            # training loop for ManipulationCNN
  benchmarks/
    bench_signatures.py             # ML-DSA-65 vs Ed25519
  tests/
    test_pipeline.py                 # core sign/verify/tamper tests
    test_registry_and_chain.py        # trust + lineage tests
    test_api.py                        # FastAPI integration tests
  cli.py                                # demo / capture / verify / batch / edit / chain
  Dockerfile, docker-compose.yml
  .github/workflows/ci.yml
```
