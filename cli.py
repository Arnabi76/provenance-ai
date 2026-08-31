"""
CLI for the Provenance demo.

    python cli.py demo
        Fully self-contained: generates a device key, "captures" (signs) a
        synthetic image, verifies it unmodified, then tampers with it and
        verifies again to show the manipulation score kicking in.

    python cli.py capture --image path.jpg --device-id cam001 --keyfile device.json
    python cli.py verify --image path.jpg
"""

from __future__ import annotations

import argparse
import os

import cv2
import numpy as np

from provenance import (
    generate_device_keypair, save_keypair, load_keypair,
    sign_capture, verify_image, TrustVerdict,
)
from provenance.registry import DeviceRegistry
from provenance.chain import sign_edit, build_chain_summary, manifest_hash
from provenance.manifest import load_manifest, sidecar_path_for


def _synthetic_photo(seed: int, size: int = 256) -> np.ndarray:
    rng = np.random.default_rng(seed)
    img = np.full((size, size, 3), 200, dtype=np.uint8)
    cv2.rectangle(img, (40, 40), (size - 40, size - 40), (30, 120, 200), thickness=-1)
    cv2.putText(img, "REAL", (60, 140), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (255, 255, 255), 3)
    noise = rng.integers(-5, 5, size=img.shape, dtype=np.int16)
    return np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)


def run_demo(workdir: str = "/tmp/provenance_demo") -> None:
    os.makedirs(workdir, exist_ok=True)
    image_path = os.path.join(workdir, "capture.jpg")
    keyfile = os.path.join(workdir, "device.json")

    print("=== Provenance demo (ML-DSA-65 capture signing + tamper detection) ===\n")

    keypair = generate_device_keypair(device_id="demo-camera-001")
    save_keypair(keypair, keyfile)
    print(f"Generated device keypair for '{keypair.device_id}' (ML-DSA-65 / Dilithium).\n")

    cv2.imwrite(image_path, _synthetic_photo(seed=1))
    manifest = sign_capture(image_path, keypair)
    print(f"Signed capture: hash={manifest.content_hash_hex[:16]}... at {manifest.captured_at}")
    print(f"Manifest written to {image_path}.c2pa.json\n")

    report = verify_image(image_path)
    print(f"Verification (untouched file): {report.verdict.value}")
    print(f"  {report.detail}\n")
    assert report.verdict == TrustVerdict.VALID_UNMODIFIED

    # Now tamper with the image and re-verify.
    tampered = cv2.imread(image_path)
    cv2.putText(tampered, "FAKE ADD", (30, 220), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 255), 3)
    cv2.imwrite(image_path, tampered)

    report2 = verify_image(image_path)
    print(f"Verification (after tampering): {report2.verdict.value}")
    print(f"  {report2.detail}")
    if report2.tamper_report:
        print(f"  ELA score: {report2.tamper_report.ela_score:.3f}, "
              f"FFT artifact score: {report2.tamper_report.fft_artifact_score:.3f}")


def run_batch_verify(image_dir: str, registry_path: str | None) -> None:
    registry = DeviceRegistry(registry_path) if registry_path else None
    exts = (".jpg", ".jpeg", ".png")
    images = sorted(
        os.path.join(image_dir, f) for f in os.listdir(image_dir)
        if f.lower().endswith(exts)
    )
    if not images:
        print(f"No images found in {image_dir}")
        return

    counts: dict[str, int] = {}
    for path in images:
        report = verify_image(path, registry=registry)
        counts[report.verdict.value] = counts.get(report.verdict.value, 0) + 1
        print(f"{os.path.basename(path):40s} {report.verdict.value}")

    print("\nSummary:")
    for verdict, count in sorted(counts.items()):
        print(f"  {verdict}: {count}")


def run_edit(image_path: str, editor_device_id: str, editor_keyfile: str, parent_image_path: str) -> None:
    if os.path.exists(editor_keyfile):
        editor_keypair = load_keypair(editor_keyfile)
    else:
        editor_keypair = generate_device_keypair(editor_device_id)
        save_keypair(editor_keypair, editor_keyfile)

    parent_manifest = load_manifest(sidecar_path_for(parent_image_path))
    new_manifest = sign_edit(image_path, editor_keypair, parent_manifest)
    print(f"Signed edit by '{editor_device_id}', linked to parent hash "
          f"{manifest_hash(parent_manifest)[:16]}...")
    print(f"Manifest: {image_path}.c2pa.json")


def run_chain(image_path: str) -> None:
    """Walk and print the edit chain for an image by following parent_manifest_hash
    links backward through a directory of sibling manifests (demo convenience:
    assumes all linked manifests' images live alongside `image_path`)."""
    manifest = load_manifest(sidecar_path_for(image_path))
    chain = [manifest]
    # In this simple demo, chain-walking requires the parent images to be
    # discoverable; for a real system, manifests would be content-addressed
    # and fetchable from a store keyed by their hash. Here we just print
    # what we can prove about the manifest we have.
    print(build_chain_summary(chain))
    if manifest.parent_manifest_hash:
        print(f"\n(To verify the full lineage, fetch and check the manifest "
              f"whose hash is {manifest.parent_manifest_hash[:16]}... from your manifest store.)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("demo")

    cap_p = sub.add_parser("capture")
    cap_p.add_argument("--image", required=True)
    cap_p.add_argument("--device-id", required=True)
    cap_p.add_argument("--keyfile", required=True, help="path to load/create the device keypair")
    cap_p.add_argument("--registry", default=None, help="optional registry.json to also enroll this device in")

    ver_p = sub.add_parser("verify")
    ver_p.add_argument("--image", required=True)
    ver_p.add_argument("--registry", default=None, help="optional registry.json to enforce trusted-device checks")

    batch_p = sub.add_parser("batch-verify")
    batch_p.add_argument("--dir", required=True, help="directory of images to verify")
    batch_p.add_argument("--registry", default=None)

    edit_p = sub.add_parser("edit")
    edit_p.add_argument("--image", required=True, help="the edited image to sign")
    edit_p.add_argument("--parent-image", required=True, help="the image this was edited from (must have a manifest)")
    edit_p.add_argument("--editor-device-id", required=True)
    edit_p.add_argument("--editor-keyfile", required=True)

    chain_p = sub.add_parser("chain")
    chain_p.add_argument("--image", required=True)

    args = parser.parse_args()

    if args.cmd == "demo":
        run_demo()
    elif args.cmd == "capture":
        if os.path.exists(args.keyfile):
            keypair = load_keypair(args.keyfile)
        else:
            keypair = generate_device_keypair(args.device_id)
            save_keypair(keypair, args.keyfile)
        manifest = sign_capture(args.image, keypair)
        if args.registry:
            DeviceRegistry(args.registry).register(args.device_id, keypair.public_key)
        print(f"Signed. Manifest: {args.image}.c2pa.json")
    elif args.cmd == "verify":
        registry = DeviceRegistry(args.registry) if args.registry else None
        report = verify_image(args.image, registry=registry)
        print(f"Verdict: {report.verdict.value}")
        print(report.detail)
    elif args.cmd == "batch-verify":
        run_batch_verify(args.dir, args.registry)
    elif args.cmd == "edit":
        run_edit(args.image, args.editor_device_id, args.editor_keyfile, args.parent_image)
    elif args.cmd == "chain":
        run_chain(args.image)
