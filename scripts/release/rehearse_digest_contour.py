#!/usr/bin/env python3
"""rehearse_digest_contour.py — digest-contour rehearsal (Ф3 pipeline step 7, BLOCKING).

Builds the release assets exactly as the pipeline does (release_assets
functions — the same code path as build_release_zip.py /
generate_digest_manifest.py), then PROVES the contour:

  clean leg     : verify_release_assets accepts the fresh assets
                  (schema + zip byte gate + sidecar agreement + guarded
                  unpack + §1.3 field-by-field against the unpacked tree,
                  digests computed by the released engine);
  negative N1   : one zip byte flipped          → REFUSED (byte gate);
  negative N2   : one component digest flipped  → REFUSED (row 5);
  negative N3   : one payload byte flipped, zip rebuilt → OLD manifest REFUSED
                  (byte gate) AND the flipped tree refuses the §1.3 comparison
                  (the «flip one byte — the contour must catch» contract).

The gate is green ONLY when the clean leg verifies AND every negative leg
is refused. A rehearsal where tampering is NOT caught fails the pipeline —
that is the point of the negative leg (proves the detector, not the happy
path). Publishes nothing; works in a temp workspace unless --out-dir.

Exit: 0 rehearsal green; 1 a leg failed (detector broken or assets
inconsistent); 2 usage; 3 fatal.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import release_assets as ra  # noqa: E402


def flip_byte(path: Path) -> None:
    with path.open("r+b") as f:
        size = f.seek(0, 2)
        pos = max(size // 2, 0)
        f.seek(pos)
        b = f.read(1)
        f.seek(pos)
        f.write(bytes([b[0] ^ 0x01]))


def main() -> int:
    ap = argparse.ArgumentParser(description="rehearse the release digest contour")
    ap.add_argument("--payload", required=True, type=Path, help="staging payload dir")
    ap.add_argument("--out-dir", type=Path, default=None,
                    help="keep artifacts here (default: temp workspace, cleaned)")
    ap.add_argument("--tag", required=True, help="release tag, e.g. v0.44.0")
    ap.add_argument("--commit", required=True, help="release commit sha (40-hex)")
    ap.add_argument("--source-date-epoch", type=int, default=None,
                    help="fixed zip mtime epoch (fixture runs MUST pin this)")
    ap.add_argument("--repo", type=Path, default=ra.REPO_ROOT,
                    help="repo used to resolve the commit time")
    args = ap.parse_args()

    payload: Path = args.payload.resolve()
    if not payload.is_dir():
        raise SystemExit(f"rehearse_digest_contour: payload dir missing: {payload}")
    if not ra.TAG_RE.match(args.tag):
        raise SystemExit(f"rehearse_digest_contour: malformed tag {args.tag!r}")
    if not ra.REPO_COMMIT_RE.match(args.commit):
        raise SystemExit(f"rehearse_digest_contour: --commit must be 40-hex, got {args.commit!r}")

    zip_name, sha_name, manifest_name = ra.asset_names(args.tag)
    work: Path = args.out_dir.resolve() if args.out_dir else None  # type: ignore[assignment]
    cleanup = work is None
    if work is None:
        work = Path(tempfile.mkdtemp(prefix="gcw-rehearsal."))
    work.mkdir(parents=True, exist_ok=True)

    fail: list[str] = []

    def leg(name: str, ok: bool, detail: str = "") -> None:
        print(f"rehearse_digest_contour: leg {name}: {'OK' if ok else 'FAIL'}{f' — {detail}' if detail else ''}")
        if not ok:
            fail.append(name)

    try:
        # ── build legs (same functions the pipeline CLIs use) ────────────────
        epoch = ra.resolve_zip_epoch(args.commit, args.repo.resolve(), args.source_date_epoch)
        zip_path = work / zip_name
        members = ra.write_zip(payload, zip_path, epoch)
        leg("build-zip", True, f"{len(members)} members, epoch {epoch}")

        index_mod, lock_mod = ra.load_payload_engine(payload, fallback_repo=ra.REPO_ROOT)
        index = index_mod.build_index(payload)
        # created_at rides the SAME fixed epoch as the zip (defect #8): one
        # payload+commit rebuilds a byte-identical manifest, as the contour
        # rehearsal itself is a reproducibility instrument.
        manifest = ra.build_manifest(tag=args.tag, commit=args.commit, payload=payload,
                                     zip_path=zip_path, index=index, lock_mod=lock_mod,
                                     created_at=ra.created_at_from_epoch(epoch))
        manifest_path = work / manifest_name
        sha_path = work / sha_name
        manifest_path.write_bytes(ra.manifest_bytes(manifest))
        sha_path.write_bytes(ra.sidecar_bytes(manifest["artifacts"]["zip_sha256"], zip_name))

        # ── clean leg ─────────────────────────────────────────────────────────
        errors = ra.verify_release_assets(manifest_path=manifest_path, zip_path=zip_path,
                                          sha_path=sha_path, expected_tag=args.tag)
        leg("clean", not errors, "; ".join(errors[:3]))

        # ── negative N1: zip byte flip ────────────────────────────────────────
        n1_zip = work / "n1.zip"
        n1_zip.write_bytes(zip_path.read_bytes())
        flip_byte(n1_zip)
        n1_errors = ra.verify_release_assets(manifest_path=manifest_path, zip_path=n1_zip)
        leg("N1-zip-flip-refused", bool(n1_errors), "caught: " + (n1_errors[0][:90] if n1_errors else "ACCEPTED — detector broken"))

        # ── negative N2: manifest component digest flip ──────────────────────
        import json
        tampered = json.loads(manifest_path.read_text())
        comps = tampered.get("components", [])
        if not comps:
            leg("N2-digest-flip-refused", False, "no components to tamper")
        else:
            d = comps[0]["digest"]
            comps[0]["digest"] = "sha256:" + ("0" if d[7] != "0" else "1") + d[8:]
            n2_manifest = work / f"n2-{manifest_name}"
            n2_manifest.write_bytes(ra.manifest_bytes(tampered))
            n2_errors = ra.verify_release_assets(manifest_path=n2_manifest, zip_path=zip_path)
            leg("N2-digest-flip-refused", bool(n2_errors),
                "caught: " + (n2_errors[0][:90] if n2_errors else "ACCEPTED — detector broken"))

        # ── negative N3: payload byte flip → rebuilt zip + flipped tree ──────
        import shutil
        tampered_payload = work / "tampered-payload"
        shutil.copytree(payload, tampered_payload)
        victims = sorted(p for p in tampered_payload.rglob("*")
                         if p.is_file() and p.stat().st_size > 0 and not p.is_symlink()
                         and not any(part in ("installer", "canon") for part in p.parts))
        if not victims:
            leg("N3-payload-flip-refused", False, "no tamable file in payload")
        else:
            victim = victims[0]
            original = victim.read_bytes()
            flip_byte(victim)
            n3_zip = work / f"n3-{zip_name}"
            ra.write_zip(tampered_payload, n3_zip, epoch)
            # (a) old manifest vs rebuilt zip — byte gate must catch
            n3a = ra.verify_release_assets(manifest_path=manifest_path, zip_path=n3_zip)
            leg("N3a-old-manifest-vs-rebuilt-zip", bool(n3a),
                "caught: " + (n3a[0][:90] if n3a else "ACCEPTED — detector broken"))
            # (b) §1.3 comparison against the FLIPPED tree — recompute must catch
            tree_manifest = json.loads(manifest_path.read_text())
            n3b = ra.compare_manifest_to_tree(tree_manifest, tampered_payload)
            leg("N3b-flipped-tree-recompute", bool(n3b),
                "caught: " + (n3b[0][:90] if n3b else "ACCEPTED — detector broken"))
            victim.write_bytes(original)
    finally:
        if cleanup:
            import shutil
            shutil.rmtree(work, ignore_errors=True)

    if fail:
        print(f"rehearse_digest_contour: VERDICT — RED (legs failed: {', '.join(fail)}); "
              f"the digest contour is NOT proven for {args.tag}")
        return 1
    print(f"rehearse_digest_contour: VERDICT — GREEN ({args.tag}: clean verified, "
          f"N1/N2/N3 tamper all caught; the contour is proven)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
