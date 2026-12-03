---
name: supply-chain-security
description: (GCW Security) Harden software supply chain — dependencies, build, artifacts, base images.

user-invocable: false
---

# supply-chain-security

Used by `GCW: Senior Security Engineer` to make builds trustworthy from
source to deploy.

## Threat surfaces

- Dependency tampering / typosquatting / dependency confusion
- Compromised maintainer accounts
- Malicious post-install scripts
- Compromised CI runners
- Unsigned artifacts
- Mutable container base images

## Controls

### Dependencies

- **Lockfiles** committed for every ecosystem (`package-lock.json`,

  `poetry.lock`,`go.sum`,`Cargo.lock`).

- **SCA scan** on every PR (Snyk / GitHub Dependabot / OSV). Block on

  high+ CVE.

- **Allowlist registries**; pin private registry mirror; deny implicit

  fallback to public for namespaced packages.

- **Disable install scripts** by default where ecosystem allows

  (`npm --ignore-scripts`).

### Build

- CI runs in isolated, ephemeral environments.
- Runners pinned by SHA; no `latest` tags.
- Build env produces SBOM (Syft / CycloneDX) per artifact.

### Artifacts

- Containers + binaries signed with Sigstore / cosign.
- Verification policy at deploy: reject unsigned or untrusted-signer.
- Promotion via immutable digest, not tag.

### Base images

- Minimal distroless / chiseled bases where possible.
- Rebased on a schedule (weekly); rebuilds patched.

## Hard rules

- No `curl | bash` in CI or Dockerfiles.

- No `latest` tags in production manifests.
- New dependency requires: license check, maintainer/last-release check,

  CVE check, justified size.

- Removed dependencies stay in `deny-list` if their removal was security-

  motivated.
