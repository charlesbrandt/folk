# Person directory layout — one person file per directory, auxiliary files beside it

**Status:** implemented (2026-12-05).

**Context:** `folk/person.py` `_person_files`, `_journal_file`. Found when a hand-grown collection kept a person's journal, todo lists and notes as `.md` files next to the person file; every one of them listed as a separate person, named by its first heading (usually a capture timestamp).

## Decision

A person directory is `{collection}/{initial}/{dir}/`.

1. If it contains a file whose stem equals `{dir}` (case-insensitive, `_` and `-` equivalent), that file is the person. Every other `.md` beside it is an auxiliary document: it is never listed, indexed or graphed as a person, and nothing is renamed or hidden on disk.
2. If it contains no such file, the legacy rule applies unchanged: every non-excluded, non-journal `.md` is a person file. Single-file directories whose file name differs from the directory keep working.
3. The associated journal is `{slug}-journal.md` when present; otherwise `journal.md` or the first `journal-*.md`. The canonical name still wins, and existing hand-named journals need no rename.

## Non-goals

- No collection name is enumerated (invariant 7); the rule is purely structural.
- No auxiliary file other than the journal is associated with the person by this change. Associating todo/notes files, or listing them in the UI, is future work if wanted.
- Directories that are not people (for example tag or topic containers) are not detected here.

## Consequences

Slugs of former auxiliary "people" leave the index at the next `folk index --rebuild`; the rebuild stays deterministic. Collections that were already one-person-per-directory are unaffected (verified by diffing person-file lists before and after across every registered collection).
