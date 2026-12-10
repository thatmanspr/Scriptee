# Scriptee Phase 1 — engineering foundations

## Scope and exit gates

This is the first development checkpoint, not completion of Phase 1. Work in ordered, independently tested increments; preserve original source and the prior development archive.

| Workstream | Acceptance criteria | State |
| --- | --- | --- |
| 1.1 Identity and baseline | Original name, isolated install, prior tests pass, source archive preserved | Initial checkpoint |
| 1.2 Configuration | Typed/ranged settings, actionable diagnostics, no file rewriting on invalid input, binding collision checks, CLI checker | Initial implementation; reserved-key and complete action registry pending |
| 1.3 Persistence | Save/recovery failure tests, backups and retention, journaled multi-file publication, schema validation, lock/conflict handling | Partial; metadata-failure recovery retention implemented |
| 1.4 Fountain | Byte-identical untouched source and localized edit preservation, full syntax fixtures, no silent loss | Pending |
| 1.5 Architecture | Document operations independent of curses; reversible transactions and stable scene identities | Pending |
| 1.6 Quality | CI, unit/branch coverage, property/fault/PTY tests, reproducible benchmarks | Initial regression suite; CI and expanded harness pending |
| 1.7 PDF baseline | Reference screenplay, actual rendered page review and competing export references; no clipping and consistent pagination | Verified on the dev30 baseline fixtures. See [PDF baseline](docs/development/PDF_BASELINE.md). |

## Customization contract

Keep existing defaults in Phase 1. Separate normal, insert, command and contextual keymaps. Build a central action registry with aliases, generated help, conflict detection (including fixed/reserved keys) and configurable chord sequences. Preserve old defaults or publish a migration guide. Validate settings without rewriting user files. Later expose theme palettes, status bar fields, view widths, completion behavior, backup retention, export profiles, and command aliases. Keep production metadata and document content separate. No heavy runtime dependencies for optional features.

## Test matrix and release procedure

For each issue: reproduce, write acceptance test, implement, run targeted tests, review adversarially, run full suite, run relevant integration/visual/performance checks, document behavior, then package. Never count tests alone as proof. Keep dev-only tooling separate from runtime dependencies. Run in temporary HOME/config paths. Linux, macOS and Windows are equal targets; macOS and Windows need real validation. Use independent fixtures and explicit failure injection for saving and PDF pagination. Publish actual measurements rather than estimates.

## Known remaining issues

- Metadata and screenplay publication is not transactional yet; a crash between writes may leave mismatched metadata. Recovery cleanup after a failed save-as can leave the old recovery slot orphaned. State schema and recovery association need redesign.
- Advisory locking, backups and stronger external modification handling are pending.
- Configuration checks cover supported value types, selected ranges and duplicate configurable keys. Hard-coded/reserved bindings and comprehensive printable geometry constraints still require review. Unknown settings are reported and preserved on disk, not applied.
- Fountain markers from the interim snapshot remain in use for backward compatibility. Full losslessness is not established.
- No PDF typography/layout overhaul yet. Font discovery corrected; the supplied archive has no bundled Courier Prime files. Reference PDFs need approval.
- Persistent incremental history, FDX, scene/page locking and other approved roadmap features are not implemented here.
- Original config path restored. Interim scripty2 config/state is not migrated automatically; legacy original recovery filename migration also pending.

## Dev3 checkpoint

Pre-save backup creation, retention, configurable disablement and failure protection are implemented. A second external-change check occurs after backup creation. Publication still has a final race window; metadata transactions and recovery migration are pending. See PROGRESS.md for the v3 acceptance-gate tracker.

### Dev4 update

Schema-1 metadata validation and corrupt-state preservation verified. Save intents and reconciliation implemented for explicit saves and new versions. Transaction acceptance remains pending cross-process isolation and real process interruption testing. Next focus: transaction conflict handling, recovery migration, and lossless Fountain fixtures.

### Dev5 update

Added transaction-level advisory locking and real subprocess-kill tests. Full concurrent editing session isolation remains pending; next priority is safe ownership of recovery snapshots and metadata, then migration and lossless Fountain fixtures.

### Dev6 update

Named editing sessions have private recovery snapshots, and shared metadata updates check their loaded fingerprint. Recovery opens a copy without deleting the source. Next: atomic recovery bundles, legacy migration and lossless Fountain fixtures.

### Dev7 update

Private autosave is an atomic bundle, including revision state and cursor; actual process interruption before bundle replacement and injected replacement failures are tested. Named recovered copies require a new path. Old hashed/split and original pre-hash snapshots are discoverable in the active recovery directory; the old temporary-name configuration directory remains a manual migration. The Linux recoverable multi-file transaction gate is complete for the defined journal and autosave protocol, not a claim of universal power-loss safety. Continue with lossless Fountain fixtures, legacy directory migration and the full fault/read-only audit.

### Dev8 update

Source-aware Fountain import is enabled for normal and recovered documents. Unchanged publication is byte-exact for tested UTF-8 fixtures; eligible text edits are patched and reparsed before acceptance. Canonical fallback retains uniform newline style/BOM but may normalize other syntax. Continue with source-preserving structural edits, metadata/annotation preservation, and broader Fountain grammar fixtures. Full fidelity is not yet accepted.

### Dev9
Structural source reuse and simple title-field patches implemented with verified reparsing. Remaining fidelity work includes multiline annotations, blank spans, duplicate identities and combined edits. 469 passing Linux tests; native macOS and Windows remain unverified.

## Dev10

Physical source spans for multiline standalone notes and extra blank elements, combined title/body editing, mixed-case inserted cues/headings and seeded regression testing are implemented. Remaining fidelity risks include duplicate correspondence, unsupported syntax and canonical fallback. Recovery directory migration and the full fault/read-only audit remain open.

## Dev11

Verified serialization now protects publication boundaries against detectable semantic changes. New draft and cover workflows retain source metadata. Added read-only guards and 11 regression cases. Full fidelity, raw-model emergency recovery, legacy directory migration and comprehensive fault/read-only acceptance remain open.


## Consolidated dev12–15 sprint

Emergency raw model recovery, historical recovery directory discovery, reserved-key validation, revision color validation, expanded read-only mutation tests and multiline title edits are implemented. 565 Linux tests pass. Recovery migration is complete for the scoped discovery-and-copy workflow, not an automatic migration of all settings. The remaining reliability gates are full source fidelity and the comprehensive fault/read-only audit. Stable element IDs and a stronger model should address ambiguous structural preservation; do not mark the phase complete prematurely. Pending baseline gates: full command inventory and measured performance/PDF reference baseline. Native platform execution remains outstanding.

## Architecture transition (dev16–18)

Incremental buffer undo and command registry integrated. The remaining reliability gates stay open until stable element identities and broader document-level transactions are available. Next: typed document adapter with lossless identity retention, metadata transactions, persistent history, complete command/config migration and platform lifecycle tests.

Dev19–20: optional saved buffer history now implemented and tested. Remaining architecture work: typed document model, stable identities, metadata-aware transactions, complete registry/configuration migration.
