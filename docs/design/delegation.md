# Delegation — how much a machine may do with an entity, set by the entity

**Status:** implemented 2026-12-10 (proposed and revised after maintainer review the same day; the maintainer's answers are in "Decisions made in review" at the end). Code: `folk/delegation.py` (levels and resolution, pure), `folk/config.py` (collection defaults, `curation` alias), `folk/person.py` (`resolve_delegation`, the agent stamp, `define_section_as_agent`), `folk/locus.py` (`collection_dir_for`), `folk/render.py`, `folk/triples.py` (`delegation_issues`), `folk define` in `folk/cli.py`; tests in `tests/test_delegation.py`. `CLAUDE.md` invariant 5 is amended (Decision 5). The open question below is settled: a stamp in the file.
**Context:** `docs/design/collection-curation.md` (the `curation` field: may a machine *create* a person file); `docs/design/reference-images.md` Decision 6 (the drafted `likeness` field: may a reference image be *emitted* to a renderer); `CLAUDE.md` invariants 4, 5 and 7; `docs/design/scope-boundary.md` (folk states facts about entities, consumers own what they do with them); the dream toolkit's `docs/design/per-project-delegation.md`, the consumer-side half of this design, which caps a project's delegation by the entities it references.

## Why

Consumers of folk keep asking the same question in different words: *may a machine do this with this figure without a human in the loop?* The dream toolkit asks it before an agent approves a render. A character-extraction pipeline asks it before minting a file. A fictional-prototyping session asks it before an agent writes a character's description. Today folk answers it once, per collection and for one action: `curation`, for minting. Everything else is answered nowhere, so each consumer invents its own answer. The dream toolkit's was a per-collection `policy.gate: self`, which broke as soon as fiction and real-person work shared one collection.

The answer depends on **who the entity is**, not on which project is asking. A fictional character can be authored, depicted and approved by an agent end to end. A real person's facts are not an agent's to settle, and some real people should not be depicted at all. One real person may choose to allow more than the default. The project should not decide any of that. It belongs in folk, next to the entity, so every consumer gets the same answer.

## The rule

> folk **states** each entity's delegation, resolved deterministically from its collection's default and its own file. Consumers **enforce** it, and may only tighten it, never loosen it.

folk never blocks a consumer. It has no way to, and per `scope-boundary.md` it shouldn't try. Its job is to make the answer addressable, fail-closed and identical for every consumer. This is the same posture as `## Appearance`: folk owns the brief, the renderer owns what it does with it.

## Decision 1 — three capabilities

| Capability | The question | Today |
|---|---|---|
| `mint` | May a machine create a file for an entity in this collection? | `curation` |
| `define` | May a machine write or rewrite the entity's curated sections (description, `## Appearance`, `## Voice`, `## Archetype`)? | never (invariant 5) |
| `depict` | May a machine generate works that represent the entity, in any medium or voice, and approve those works itself? | unanswered |

`depict` is deliberately broad. Showing someone in an image, describing them in prose and speaking as them in the first person (`folk render --format soul`) are all representations of the entity. One question covers them. A separate `speak_as` capability was considered and folded in: it would make one consumer's medium a permanent part of the vocabulary. If a real need appears to treat one medium differently, that is a new spec, not a new person-file key.

The list is closed. A consumer that needs a new capability proposes it in a spec, so the vocabulary cannot drift into per-consumer flags. `mint` is a property of a collection, not of an entity that doesn't exist yet, so it is only ever set in `COLLECTION.json`.

**Why `likeness` is not a fourth capability.** A reference image is not a decision an agent makes. It is an asset folk would *hand out*, one that makes a specific face reproducible by any machine that receives it. That is a release rule on folk's own output, and `reference-images.md` Decision 6 already specifies it (`likeness: emit`, withheld by default). The two compose: a consumer with `depict: agent` still receives no reference image unless the collection also emits likeness. This spec does not touch that key.

## Decision 2 — three levels, ordered, fail closed

Each capability resolves to one of three levels:

- `none`: a machine must not do this, even with a human's approval in the loop. (Example: a real person who has asked not to be depicted.)
- `human`: a machine may do it only with a human approving each time. **This is the default for every capability, everywhere.**
- `agent`: a machine may do it unattended.

They are ordered `none < human < agent`. Absent, unreadable, misspelled or unknown values resolve to `human`, never to `agent` or `none`. That is the same fail-closed shape `curation` already uses. A typo must not silently grant power, and it must not silently forbid a depiction a human approved either.

## Decision 3 — collection default, then per-entity override

**Collection default.** It lives in `COLLECTION.json`, the descriptor `curation` already uses. No second policy file (`reference-images.md` Decision 6 already argued this):

```json
{"delegation": {"mint": "agent", "define": "agent", "depict": "agent"}}
```

A fictional-character collection used for prototyping might ship exactly that. A real-person collection ships nothing, and gets `human` across the board. Nothing in code puts a ceiling on what a collection may grant. Raising a real-person collection's default is possible, decided case by case by whoever owns it, and the default is no.

**Per-entity override.** A new optional `## Delegation` section on person and Locus files, parsed with the existing `- label: value` convention:

```markdown
## Delegation
- depict: none
- basis: asked not to appear in generated work
```

Two asymmetric rules:

- **Tightening is always allowed.** A file may lower any capability below its collection default, and needs no justification.
- **Loosening requires a `basis:` line.** A file may raise a capability above its collection default only with a non-empty `basis:` saying why, typically the depicted person's own consent. Without one, the raise is ignored, the collection default stands, and `folk index --verify` reports it. `basis` is plain free text for a human reader. folk does not judge it, date it or link it; it only requires that someone wrote one.

`## Delegation` is Bedrock and human-only, like `## Appearance`. No machine writes it, whatever `define` says (Decision 5).

## Decision 4 — folk emits the resolved answer, nothing more

`folk render --format dream --json` and `--format soul` gain a `delegation` key: the three capabilities fully resolved, plus `basis` when an override used one. They always emit all three, so a consumer never has to re-derive defaults. Resolution is a pure function of two files on disk: no LLM, no network, byte-identical across runs (invariant 4).

The consumer combines it. The dream toolkit's rule is: effective = the minimum of the project's request and every referenced entity's level. A project referencing one real person who has `depict: human` cannot self-approve, however permissive the rest of its cast is.

## Decision 5 — `define: agent` lets a machine write curated sections, where granted

Invariant 5 ("a machine never overwrites a human's curation") was written for folk's original use: real people, where a wrong machine-written fact about someone is the harm. In fictional prototyping it gets in the way. There, an agent drafting and redrafting a character's description directly is the point, and routing every edit through `folk review` adds friction with nothing real to protect.

So where `define` resolves to `agent`, a machine may write the entity's curated sections directly. Three limits hold everywhere:

- **Never `## Delegation`.** A machine may never widen its own permissions, in any collection.
- **A human's edit wins.** Once a human edits a file, it is theirs, and a machine stops rewriting it. This is the convention `collection-curation.md` already documents. A human who wants the agent to keep going re-grants it by adding `- define: agent` with a `basis:` (for example, "still prototyping") to the file's own `## Delegation`.
- **Elsewhere nothing changes.** Where `define` is `human` (every real-person collection, by default), a machine still only *proposes* (a `level: bedrock` journal suggestion), and a human accepts through `folk review`.

Implementing this amends invariant 5 to: "a machine never overwrites a human's curation unless the entity's resolved `define` is `agent`". The amendment lands in the same commit as the write path, not before it.

## Decision 6 — `curation` becomes an alias

Existing descriptors keep working. `{"curation": "agent"}` reads as `delegation.mint: agent`. If both forms are present and disagree, the more restrictive one wins and `--verify` reports the conflict. The old key stays readable indefinitely and is documented as an alias. No collection descriptor has to change on the day this lands.

## What this does not do

- **No enforcement.** folk cannot stop a consumer from ignoring the answer, and does not try. A consumer that ignores it is a bug in that consumer.
- **No per-project or per-consumer entries in folk.** "Project X may depict her" is a consumer-side decision bounded by folk's answer, not a folk fact (`scope-boundary.md`).
- **No consent workflow.** `basis:` records that consent was obtained. Obtaining it is a human matter outside any tool.
- **No collection names in code** (invariant 7). Defaults come only from each collection's own descriptor.
- **No change to `likeness`** (Decision 1).

## Scope for v1

- `config.py`: read `delegation` from `COLLECTION.json`, plus the `curation` alias, fail closed per capability.
- `person.py`: parse `## Delegation` on person and Locus files, applying the tighten/loosen rules. A machine write path for curated sections, gated on resolved `define: agent` and refusing `## Delegation` and human-edited files.
- `render.py`: a `delegation` key in `--format dream --json` and `--format soul`, with a line in the readable form.
- `index --verify`: report ignored loosenings (no `basis:`), alias conflicts and unknown capability names.
- `CLAUDE.md`: the invariant 5 amendment (Decision 5).
- Tests: one fail-closed test per capability and level, a tighten test, a loosen-with and loosen-without-`basis` test, an alias-conflict test, refusal tests for the `define` write path (`## Delegation`, a human-edited file, `define: human`), a determinism diff, and the existing no-collection-names grep extended to the new code.
- Docs: the `folk` skill (the section, the table and the amended invariant), plus annotations on `collection-curation.md` and `reference-images.md` pointing here.

**Settled during implementation (maintainer's choice, 2026-12-10): a stamp in the file.** How folk tells that "a human edited this file", which the `define` write path depends on. Options were git authorship, a marker the machine writer leaves that a human edit removes, or a journal event per machine write. The marker won: it needs no git, no registered journal root, and no change to the frozen journal schema, and it is a fact about the file kept in the file itself, so nothing is authoritative in two places (invariant 1).

- Every machine write (`create_person_file_as_agent` and `define_section_as_agent`) ends the file with one line, `<!-- folk:agent-written sha256:<12 hex> -->`, hashing the rest of the file (stamp lines removed, trailing whitespace trimmed, one final newline).
- The file counts as machine-owned only while exactly one stamp is present and matches. Any human edit breaks the hash. Any folk command that rewrites the file (`folk link`, `folk tag`, a `folk review` accept) drops the stamp, since those are human-driven too. A missing, stale or duplicated stamp means a human owns the file (fail closed).
- Parsers skip the stamp line, so it never reaches a bio, a section, the index or a render.
- A human hands an edited file back with `- define: agent` plus a non-empty `basis:` in its own `## Delegation`. That explicit regrant bypasses the stamp check. `define` must still resolve to `agent`.
- `folk define <ref> <section> [--text T]` (stdin by default) is the CLI form. It exits 2 with nothing written on a refusal. Section text may not contain a `#`/`##` heading or a stamp, so a write cannot smuggle in a `## Delegation`.

## Decisions made in review (2026-12-10)

1. **`define: agent` is allowed**, for fictional prototyping. The original human-only rule was for reality and non-fiction (Decision 5).
2. **Granting agent-level delegation for real people** is configurable and decided case by case, and the default is no. folk puts no ceiling on it in code (Decision 3).
3. **`speak_as` folds into `depict`**, and `likeness` stays its own emission rule in `reference-images.md`, not a delegation capability (Decision 1).
4. **`basis:` stays simple**: free text, required only for loosening, with no date or journal link for now (Decision 3).
