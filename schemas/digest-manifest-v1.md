# Digest manifest `gcw.digest-manifest/1` — the release channel contract (Ф3)

Status: **frozen** (ratified proposal of the release-train owner, GWS; accepted by the
Tech Lead 2026-11). This document is the normative text; the machine contract is
`schemas/digest-manifest.schema.json` (JSON Schema draft-07). The installer
(`installer/manifest.py`, `installer/release.py`) implements exactly this text; any
divergence is a bug in one of the two, never a license to improvise.

Revision 2026-11-24 (Ф3 producer wave, GWS): §2 corrected — the normative
digest formula is now verbatim the live engine's
(`installer.index.tree_digest`); the earlier prose described a form the
engine never implemented (finding, fixed per the TL brief rule; the frozen
machine contract is byte-untouched). Producer tooling:
`scripts/release/` (build → manifest → validate → rehearse).

## 1. What the manifest is

Every GCW release ships three assets next to the release object (proposal §2 —
asset naming is part of this contract):

```text
<tag>.zip                    the release source zip (the epoch's source tree)
<tag>.zip.sha256             sha256sum-format line of the zip bytes
<tag>.digest-manifest.json   the digest manifest (this spec)
```

The manifest is the installer's supply-chain contract: it inventories every
deployable component of the epoch, pins the canon block, and names the zip's
byte digest. The installer NEVER trusts a release it cannot verify field-by-field
against the unpacked bytes (§4).

## 2. The `sha256-tree-v1` digest algorithm

The formula for every tree (directory) digest in the manifest and in `gcw.lock`:

- **File level:** `sha256(file bytes)` — the plain sha256 of the bytes,
  lowercase hex.
- **Directory level:** over ALL regular files of the tree, ordered by the
  UTF-8 bytes of `<relpath>` (lexicographic, ascending), concatenate the
  per-file lines

  ```text
  <file-sha256-hex>  <relpath-utf8>
  ```

  (two spaces = the `sha256sum` output form) — one line per file in that
  order, then the directory digest is `sha256(the concatenation)`.

- **Rendering:** tree digests carry the engine lock-digest prefix —
  `sha256:<hex>` — the exact string `gcw.lock` pins, so manifest-vs-lock and
  manifest-vs-unpacked-tree comparison is plain byte equality. RAW byte digests
  (`artifacts.zip_sha256`, `canon.registry_sha256`, `canon.manifest_sha256`,
  `chain.previous_manifest_sha256`) are **bare lowercase hex** (the
  `sha256sum` space).

- **Engine implementation:** `installer.index.tree_digest` (single source of
  truth — the §5 cache, the lock, the manifest verifier and the tests all call
  it; nobody re-implements the formula). Reference rendering, normative by
  this section: sort keys by their UTF-8 bytes, ascending; for each key
  update the running sha256 with
  `sha256(file_bytes).hexdigest().encode("ascii")`, `b"  "`,
  `relpath.encode("utf-8")`, `b"\n"`; prefix the final hex with `sha256:`.

- **Revision history — the NUL-chunk prose error (honest record).** The
  ratified `sha256-tree-v1` is the line-list form above: that is what the
  frozen machine contract `gcw.digest-manifest/1` (accepted from the GWS
  release-train proposal §1.1–1.2) has defined since the freeze, and what
  the live engine implements — the F3 engine landing (origin/main,
  `installer.index.tree_digest`) regenerated every shipped `gcw.lock` in
  this digest space. A producer-wave prose revision of this section
  (2026-11-24) briefly described a NUL-chunk concatenation
  (`<relpath> 0x00 <file-bytes> 0x00`) as normative — an ERROR: it took
  the engine's truth from the pre-F3 state (v0.43.0), i.e. from BEFORE
  the ratification. Corrected here to the ratified form; the algorithm
  NAME is unchanged (`sha256-tree-v1`) and the frozen machine contract
  (`schemas/digest-manifest.schema.json`) is untouched. The TL divergence
  rule — «formula divergence is a finding, not silence» — did its job:
  the seam fixture test (`tests/test_release_producer.py::
  test_spec_formula_matches_engine_tree_digest`) refused the wrong prose
  against the live engine, and this correction closes that finding. The
  binding invariant stands: the manifest's `components[].digest` must
  stay byte-equal to the `gcw.lock` pins (this section's rendering
  rule). The producer tooling (`scripts/release/`) computes all
  component digests via the engine package shipped in the tree being
  processed and never re-implements the formula; the seam test above
  keeps pinning the spec text against the live
  `installer.index.tree_digest` so future drift fails CI in either
  direction.

Empty directory (no files): sha256 over the empty byte string. Symlinks and
special files are not members of any tree: the installer refuses zips carrying
them (§5 unpack guards).

## 3. Manifest fields

| field | type | semantics |
|---|---|---|
| `format` | `"gcw.digest-manifest/1"` | format tag; the installer parses the MAJOR (`1`) and refuses an unknown major (fail-closed), never best-effort parses. |
| `tag` | string | the release tag; exact-match against the requested tag. |
| `created_at` | ISO-8601 UTC | release epoch (commit date), pinned for reproducibility — same doctrine as the zip epoch (§2/§5 VG-13 line); informational for the installer, load-bearing for the frozen-manifest gate. Field format is unchanged, so contract v1 stays MAJOR-compatible. |
| `repo_commit` | 40-hex | the source commit the zip was cut from; the release-channel lock records it as `repo_sha`. |
| `digest_algorithm` | `"sha256-tree-v1"` | names the §2 formula. |
| `generator` | `{name, version}` | the producing tool. |
| `artifacts` | `{zip, zip_sha256}` | asset name + bare sha256 of the zip bytes. |
| `coverage` | object | informational notes; typed, never gated. |
| `canon` | `{registry_sha256, manifest_sha256, cr_count, updated}` | the canon epoch. Rules (kind `rule`) are NOT in `components[]` — they ride this block (§5, row 7). |
| `components[]` | `{kind, id, version, digest, source_path, carrier}` | every non-rule deployable component; `kind` ∈ skill/instruction/agent/prompt. |
| `chain` | `{previous_tag, previous_manifest_sha256}` (optional) | provenance to the previous asset release; null fields on the first. |

## 4. Verification flow (the release channel)

`release@<tag>` resolves and installs ONLY through this contour
(`installer/release.py`); there is no shortcut that installs release bytes
without it:

1. **Fetch** the release object for `tag` and download all three assets
   (§6 transport). A missing release or any missing asset is a typed refusal
   (`RELEASE-FETCH`), never a fallback to other bytes.
2. **Zip byte gate:** `sha256(downloaded zip bytes) == manifest.artifacts.zip_sha256`
   — mismatch is a hard `DIGEST-MISMATCH` (R-03 fetch-side discipline, §5 of the
   installer design). The `<tag>.zip.sha256` asset, when present, must agree
   with the manifest pin (a disagreement between the two published pins is a
   refusal — the channel never picks a side).
3. **Unpack** into a staging tree with the zip-slip guards (§5 unpack): regular
   files and directories only, no symlink/hardlink members, no absolute paths,
   no `..` segments, no escaping the staging root.
4. **Index** the staging tree with the standard `build_index` (all spec §4/§6
   fail-closed gates run over release bytes exactly as over dev bytes). The
   staging tree — not git — is the byte source of the whole install.
5. **`match_manifest`** — the field-by-field §1.3 comparison (table below).
6. **Canon gate (Г-3 + в.9):** `sha256(unpacked canon/registry.md) ==
   manifest.canon.registry_sha256`, the shipped `canon/manifest.json` sha256
   pin matches, and the CR-id count matches `canon.cr_count`. ANY mismatch is a
   **REFUSED** (`RefusedError`, code `PIN-HASH`) — the release channel never
   degrades the runtime canon gate to a warning; the dev channel keeps the
   warning (в.9 surfaces split, F-07).
7. **Install:** the standard §4.1 pipeline (plan → stage → verify → swap →
   record) runs over the staging tree — same gates, same atomic swaps, same
   ownership discipline as the dev channel. The lock records `channel: release`,
   `release: <tag>`, `repo_sha: manifest.repo_commit`; cache provenance is
   `release:<tag>`.

### §1.3 — `match_manifest`, field-by-field

Every row is a REFUSAL when it fails (`installer.errors` code in parens):

| # | rule | failure code |
|---|---|---|
| 1 | `tag` exactly equals the requested tag | `MANIFEST-MISMATCH` |
| 2 | `format` major is known (`1` today) | `MANIFEST-FORMAT` |
| 3 | every manifest `components[]` entry EXISTS in the unpacked index | `MANIFEST-MISMATCH` |
| 4 | `version` exactly equals the unpacked component's version | `MANIFEST-MISMATCH` |
| 5 | `digest` equals the unpacked component's sha256-tree-v1 digest | `DIGEST-MISMATCH` |
| 6 | `source_path` equals the unpacked component's `source_path` | `MANIFEST-MISMATCH` |
| 7 | kind `rule` never appears in `components[]`; rules are covered by the canon block (Г-3 pin + `cr_count`) | `MANIFEST-MISMATCH` |
| 8 | every non-rule plan step of THIS install appears in `components[]` (plan coverage) | `MANIFEST-MISMATCH` |
| 9 | `canon.registry_sha256` == sha256 of the unpacked registry (Г-3) | `PIN-HASH` (REFUSED, в.9) |
| 10 | shipped `canon/manifest.json` sha256 pin matches the unpacked registry | `PIN-HASH` (REFUSED, в.9) |
| 11 | `canon.cr_count` == number of CR-id sections in the unpacked registry | `MANIFEST-MISMATCH` |

## 5. Unpack guards (zip-slip)

A release zip is untrusted input. The unpacker (`installer.release.unpack_zip`)
refuses the whole zip when any member: is a symlink/hardlink or special entry;
carries an absolute path, a drive letter, or a `..` path segment; escapes the
staging root by any construction; pushes the total uncompressed size past the
documented cap (256 MiB). Nothing is written before the whole central directory
passes the guards.

## 6. Transport

Default: GitHub REST (`GET /repos/{owner}/{repo}/releases/tags/{tag}`), asset
download over HTTPS, `Authorization: Bearer <token>` — the `gh` CLI is never
used here (the bearer-scheme rule is standing owner doctrine). The token is read
from the environment only (`GCW_RELEASE_TOKEN`, then `GH_TOKEN`, then
`GITHUB_TOKEN`), never logged, never echoed. Repo coordinates default to
`Korrnals/GCW`, overridable via `GCW_RELEASE_REPO`.

`GCW_RELEASE_API_BASE` overrides the API base; when it points at an existing
FILESYSTEM directory, the local-dir transport reads the three assets from that
directory — the seam used by the test suite (fake release objects, fully local)
and available for air-gapped installs. The verification flow (§4) is identical
on every transport: the transport locates bytes, it never weakens gates.

## 7. Rollback from release assets (§7 of the installer design)

- `rollback --to release@<tag>`: fetch + verify the release (§4 steps 1–6),
  then the standard §7 pipeline runs with the UNPACKED ZIP as the target-epoch
  snapshot tree. The target component set comes from `manifest.components[]` +
  canon; removals of own entries absent from the target ride the ownership
  registry as before.
- For locks of the manifest epoch (the lock carries `release: <tag>`, or the
  caller names `release@`), the per-component byte walk in
  `_materialize_snapshot` gains the release-zip leg: cache → **release zip
  (digest-verified per component against the lock pins, bytes stored into the
  cache with provenance `release:<tag>`)** → working tree → git history.
- The git interim REMAINS the fallback for pre-Ф3 epochs. Documented boundary:
  **the manifest epoch starts with the first asset release** — locks older than
  it carry no release pointer and fall through to git history exactly as in Ф2.
  Nothing in the Ф2 rollback scenarios changes.

## 8. Cache contour

Release zips are cached at `<state>/cache/releases/<tag>.zip` (the §5 release
reuse slot, F-15 layout) and re-verified by byte digest on every reuse; a
cached zip whose digest no longer matches the manifest pin is discarded and
re-fetched. Per-component cache entries filled from a release carry
`fetched_from: "release:<tag>"` and satisfy the same restore-side digest
discipline as git-sourced entries.

## 9. Versioning of this contract

The manifest format is versioned by its MAJOR only (`gcw.digest-manifest/<M>`).
An installer faced with an unknown M refuses (`MANIFEST-FORMAT`); minor-capable
fields (informational strings, `coverage`) may grow without a major bump.
Changes to digest formulas, required fields, or asset naming REQUIRE a major
bump and a synchronized installer release.
