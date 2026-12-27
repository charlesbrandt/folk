# Association notes — saying something about a link

**Status:** implemented 2026-12-26. `person._parse_associations` returns `note`; `folk show` prints it; `folk index --rebuild` carries it onto the curated triple; tests in `tests/test_identifiers_and_notes.py`.

## Why

An association says who is linked to what and how (`appears_in`), but not what happens there. That ended up in free sections that nothing connects to the link.

## Format

An indented `- note:` line directly under the association:

```markdown
## Associations
- [A Book](work:a-book) — appears_in
  - note: waits at the door
```

One line per association. The note is prose, never a key folk interprets.

## Decisions

- Only an indented line starting `- note:` is read this way. Any other line in the section parses as before.
- The index record already has an optional `note`, so the record shape is unchanged.
- The dream JSON's `associations` strings are unchanged, so consumers and their compiled prompts are unaffected.
- No command writes notes yet. A human edits the file.
