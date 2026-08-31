# Architecture

## System overview

```
                     ┌─────────────────────────────────────────────┐
                     │              DEVICE REGISTRY (CA)             │
                     │  registry.json: {device_id -> pubkey, status} │
                     └───────────────▲─────────────────┬─────────────┘
                                      │ register/revoke  │ is_trusted?
                                      │                  │
   ┌──────────────┐   sign(hash,ts,id) ┌──────────────┐   │  ┌──────────────┐
   │   DEVICE     │ ─────────────────► │   CAPTURE     │   │  │   VERIFIER   │
   │ (ML-DSA-65   │                    │  (manifest    │   │  │ (checks sig, │
   │  keypair)    │                    │   .c2pa.json) │   │  │  registry,   │
   └──────────────┘                    └──────┬────────┘   │  │  tamper CNN) │
                                               │             │  └──────┬───────┘
                                               ▼             │         │
                                        ┌──────────────┐    │         ▼
                                        │  image.jpg   │────┴──►  TrustVerdict
                                        │  + manifest  │      (unmodified / edited-
                                        └──────┬───────┘       low-risk / edited-
                                               │                high-risk / signature-
                                     legitimate │ edit           invalid / untrusted-
                                               ▼                device / no-manifest
                                        ┌──────────────┐
                                        │  EDIT CHAIN   │  editor re-signs, links
                                        │  (chain.py)   │  parent_manifest_hash
                                        └──────────────┘
```

## Data flow: capture → verify

1. **Device provisioning**: a device (or the CA on its behalf, in the demo)
   generates an ML-DSA-65 keypair. The public key is enrolled in the
   `DeviceRegistry` under the device's ID; the secret key never leaves
   the device (in the demo it's written to a local JSON file for
   simplicity — see `keys.py` docstring for the production caveat).
2. **Capture**: at the moment of capture, `capture.py` hashes the raw
   file bytes (SHA-256) and signs `(hash, timestamp, device_id)` with
   the device's secret key, producing a `ProvenanceManifest`.
3. **Distribution**: the image + manifest travel together (as a sidecar
   `.c2pa.json` in this repo; real C2PA embeds it in-file).
4. **Verification** (`verify.py`), in order:
   - Recompute the manifest's signature check — does it verify against
     the public key embedded in the manifest itself? If not →
     `SIGNATURE_INVALID`.
   - If a registry is supplied: is the claimed `device_id` actually
     registered, non-revoked, **and** does its registered key match the
     key in this manifest? If not → `UNTRUSTED_DEVICE` (this is what
     stops an attacker from self-signing a fresh keypair and claiming to
     be an existing trusted device).
   - Recompute the current file's hash. Matches the manifest? →
     `VALID_UNMODIFIED`. Doesn't match? → run the tamper detector
     (`tamper_detector.py`) and classify as `VALID_MODIFIED_LOW_RISK` or
     `VALID_MODIFIED_HIGH_RISK` based on the manipulation score.
5. **Legitimate edits** (`chain.py`): an editing tool signs a *new*
   manifest for the edited file, linking back to the previous manifest's
   content-hash (`parent_manifest_hash`) — building a provable lineage
   instead of breaking the chain every time a crop or color-grade happens.

## Module responsibilities

| Module | Responsibility |
|---|---|
| `provenance/keys.py` | ML-DSA-65 keypair generation, save/load |
| `provenance/manifest.py` | Manifest schema, JSON (de)serialization |
| `provenance/capture.py` | Capture-time hashing + signing |
| `provenance/registry.py` | Trusted device registry / mini CA |
| `provenance/chain.py` | Edit-chain signing + lineage verification |
| `provenance/tamper_detector.py` | ELA + FFT heuristic scoring, CNN slot |
| `provenance/verify.py` | Orchestrates signature + registry + tamper checks into a `TrustVerdict` |
| `api/server.py` | FastAPI HTTP service wrapping the above |
| `webapp/index.html` | Browser UI for register/capture/verify |
| `training/` | Synthetic splice-dataset generator + CNN training loop |
| `benchmarks/` | ML-DSA-65 vs Ed25519 performance comparison |

## Why these design choices

- **Registry is separate from the manifest.** A manifest alone can only
  prove internal consistency (signature matches the key it carries) —
  never *trust*. Trust requires an out-of-band authority mapping
  device IDs to keys, which is exactly what a registry/CA is for. This
  mirrors how TLS certificates need a CA, not just a self-signed cert.
- **Verdicts are graded, not binary.** A flat "real/fake" throws away
  information a downstream consumer (a newsroom editor, a platform's
  trust & safety team) actually needs: was this untouched, or edited-
  and-plausible, or edited-and-suspicious? The five-way `TrustVerdict`
  preserves that distinction.
- **Heuristic detector first, learned model second.** ELA and FFT
  artifact scoring need zero training data and are real, established
  forensic techniques — they make the repo useful on day one. The CNN
  slot (`ManipulationCNN` + `training/`) is there for when real labeled
  data is available, without needing to change any calling code.
