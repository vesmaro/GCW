# ZCode Integration

Deploys the GCW agent/skill canon into a **zcode** user profile.

- **Installer:** [`install_zcode.py`](install_zcode.py) (run via `make install-zcode`)
- **Docs:** [EN](../../docs/en/zcode_integration.md) · [RU](../../docs/ru/zcode_integration.md)
- **Make targets:** `install-zcode`, `uninstall-zcode`, `list-zcode`, `verify-zcode`
  (override the zcode storage root with `ZCODE_HOME=/path`)

The installer imports shared helpers from the repo's `scripts/` directory
(`manage_customizations.py`); it resolves that path relative to its own
location, so it works from this `integrations/zcode/` home.

See the top-level [`integrations/README.md`](../README.md) for the
cross-integration command shape and layout convention.