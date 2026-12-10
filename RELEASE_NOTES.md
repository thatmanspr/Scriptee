# Scriptee 3.0.1 — First public stable release family

This maintenance release builds on the 3.0.0 Linux stable checkpoint. It fixes annotation ownership and identity validation, improves dependency diagnostics and installation hygiene, and refreshes the user guide and cheat sheet. The approved screenplay formatting is unchanged.

## What is new in Scriptee 3

Scriptee 3.0.0 is an offline, keyboard-first Fountain editor under GPLv3. Original Scriptee authors and contributors retain their attribution. This release builds on the supplied upstream snapshot and the local development history.

- Safer saves with exact-byte backups, staged publication, external-change checks, recovery journals and per-session crash recovery. The editor preserves supported imported Fountain annotations, scene labels, title fields, BOMs and line endings.
- Undo and redo with stable element identity, optional saved history, alternate branches, draft comparison and selective restoration.
- Visual element selection, word motions, screenplay text objects, named registers, macros, clipboard integration, regex and fuzzy search and a local dictionary.
- One physical PDF layout for page estimates and export. Embedded Courier Prime, numbered production exports by default, and independent controls for bold headings, scene numbers and transitions.
- `:scriptlock` issues scene and page labels together. It handles page starts inside continuing speeches, lettered overflow pages, scene insertions and omissions, and revised-page PDFs.
- `:sceneunlock` supports individual corrections to an issued script. Released scenes receive provisional display numbers until relocked.
- Offline FDX conversion for a documented subset, plus headless PDF export, analytics and draft comparison.

The stable release passed all 42 Linux acceptance gates on Arch Linux x86-64 with ext4 and Kitty, including owner approval of the professional PDFs. Native macOS and Windows validation is deferred. See [PORTABILITY](PORTABILITY.md), [REFERENCE](REFERENCE.md), and [public acceptance tracker](https://github.com/thatmanspr/Scriptee).
