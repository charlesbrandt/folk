# Delegation — how much a machine may do with an entity, set by the entity

**Status:** proposed 2026-12-10, not implemented. Contains stop-and-asks (see "Open questions for a human"); nothing here should be built until those are answered.
**Context:** `docs/design/collection-curation.md` (the `curation` field: may a machine *create* a person file); `docs/design/reference-images.md` Decision 6 (the drafted `likeness` field: may a reference image be *emitted* to a renderer); `CLAUDE.md` invariants 4, 5 and 7; `docs/design/scope-boundary.md` (folk states facts about entities, consumers own what they do with them); the dream toolkit's `docs/design/per-project-delegation.md`, the consumer-side half of this design, which caps a project's delegation by the entities it references.

## Why

Consumers of folk keep asking the same question in different words: *may a machine do this with this figure without a human in the loop?* The dream toolkit asks it before an agent approves a render. A character-extraction pipeline asks it before minting a file. A persona agent asks it before speaking as someone. Today folk answers it twice, both times per collection and for one action each: `curation` for minting, and `likeness` (drafted) for reference images. Everything else is answered nowhere. Each consumer then invents its own answer, and the dream toolkit's was a per-collection `policy.gate: self`. That broke as soon as fiction and real-person work shared one collection.

The answer depends on **who the entity is**, not on which project is asking. A fictional character can be authored, depicted and approved by an agent end to end. A real person's facts are not an agent's to settle, and some real people should not be depicted at all. One real person (the maintainer, about themself) may choose to allow more than the default. The project should not decide any of that. It belongs in folk, next to the entity, so every consumer gets the same answer.

## The rule

> folk **states** each entity's delegation, resolved deterministically from its collection's default and its own file. Consumers **enforce** it, and may only tighten it, never loosen it.

folk never blocks a consumer. It has no way to, and per `scope-boundary.md` it shouldn't try. Its job is to make the answer addressable, fail-closed and identical for every consumer. This is the same posture as `## Appearance`: folk owns the brief, the renderer owns what it does with it.

## Decision 1 — a small, fixed set of capabilities

Delegation is not one switch. A fixed vocabulary of capabilities, each answered separately:

| Capability | The question | Today |
|---|---|---|
| `mint` | May a machine create a file for an entity in this collection? | `curation` |
| `define` | May a machine write or rewrite the entity's curated sections (description, `## Appearance`, `## Voice`, `## Archetype`)? | never (invariant 5) |
| `depict` | May a machine generate works that show or describe the entity, and approve those works itself? | unanswered |
| `likeness` | May a reference image of the entity be emitted to a renderer? | `likeness` (drafted) |
| `speak_as` | May an agent take on the entity's voice (`folk render --format soul`)? | unanswered |

The list is config-shaped but closed. A consumer that needs a new capability proposes it in a spec, not in a person file, so the vocabulary cannot drift into dozens of per-consumer flags. `mint` is a property of a collection, not of an entity that doesn't exist yet, so it is only ever set in `COLLECTION.json`.

## Decision 2 — three levels, ordered, fail closed

Each capability resolves to one of three levels:

- `none`: a machine must not do this, even with a human's approval in the loop. (Example: a real person who has asked not to be depicted.)
- `human`: a machine may do it only with a human approving each time. **This is the default for every capability, everywhere.**
- `agent`: a machine may do it unattended.

They are ordered `none < human < agent`. Absent, unreadable, misspelled or unknown values resolve to `human`, never to `agent` or `none`. That is the same fail-closed shape `curation` and `likeness` already use. A typo must not silently grant power, and it must not silently forbid a depiction a human approved either.

## Decision 3 — collection default, then per-entity override

**Collection default.** It lives in `COLLECTION.json`, the descriptor `curation` and `likeness` already use. No second policy file (reference-images.md Decision 6 already argued this):

```json
{"delegation": {"mint": "agent", "define": "agent", "depict": "agent", "likeness": "agent", "speak_as": "agent"}}
```

A fictional-character collection might ship roughly that. A real-person collection ships nothing, and gets `human` across the board.

**Per-entity override.** A new optional `## Delegation` section on person and Locus files, parsed with the existing `- label: value` convention:

```markdown
## Delegation
- depict: none
- basis: asked not to appear in generated images (conversation, 2026-11)
```

Two asymmetric rules:

- **Tightening is always allowed.** A file may lower any capability below its collection default, and needs no justification.
- **Loosening requires a `basis:` line.** A file may raise a capability above its collection default only with a non-empty `basis:` saying why, typically the depicted person's own consent. Without one, the raise is ignored, the collection default stands, and `folk index --verify` reports it. The `basis` is free text for a human reader. folk does not judge it; it only requires that someone wrote one.

`## Delegation` is Bedrock, human-only, like `## Appearance`. No machine writes it, whatever `define` says (Decision 5).

## Decision 4 — folk emits the resolved answer, nothing more

`folk render --format dream --json` gains a `delegation` key: the five capabilities fully resolved, plus `basis` when an override used one. It always emits all five, so a consumer never has to re-derive defaults. Resolution is a pure function of two files on disk: no LLM, no network, byte-identical across runs (invariant 4). `--format soul` carries it too, since `speak_as` is that format's own question.

The consumer combines it. The dream toolkit's rule is: effective = the minimum of the project's request and every referenced entity's level. A project referencing one real person who has `depict: human` cannot self-approve, however permissive the rest of its cast is.

## Decision 5 — `define: agent` does not repeal invariant 5 by itself

Invariant 5 says a machine never overwrites a human's curation. `define: agent` is the first thing in folk that would let a machine *write* curated sections at all. So it is deliberately narrow:

- It applies only to files no human has edited. This is the convention `collection-curation.md` already documents ("once a human edits an agent-curated file, it is theirs"), now with a consumer that depends on it.
- It never covers `## Delegation` itself. A machine may never widen its own permissions.
- Where it is not granted, the existing path stands: a machine *proposes* (a `level: bedrock` journal suggestion) and a human accepts through `folk review`.

Whether even this narrow form is acceptable is the first stop-and-ask below.

## Decision 6 — `curation` and `likeness` become aliases

Existing descriptors keep working. `{"curation": "agent"}` reads as `delegation.mint: agent`, and `{"likeness": "emit"}` as `delegation.likeness: agent`. If both forms are present and disagree, the more restrictive one wins and `--verify` reports the conflict. The old keys stay readable indefinitely and are documented as aliases. No collection descriptor has to change on the day this lands.

## What this does not do

- **No enforcement.** folk cannot stop a consumer from ignoring the answer, and does not try. A consumer that ignores it is a bug in that consumer.
- **No per-project or per-consumer entries in folk.** "Project X may depict her" is a consumer-side decision bounded by folk's answer, not a folk fact (`scope-boundary.md`).
- **No consent workflow.** `basis:` records that consent was obtained. Obtaining it is a human matter outside any tool.
- **No collection names in code** (invariant 7). Defaults come only from each collection's own descriptor.

## Scope for v1

- `config.py`: read `delegation` from `COLLECTION.json`, plus the two aliases, fail closed per capability.
- `person.py`: parse `## Delegation` on person and Locus files, applying the tighten/loosen rules.
- `render.py`: a `delegation` key in `--format dream --json` and `--format soul`, with a line in the readable form.
- `index --verify`: report ignored loosenings (no `basis:`), alias conflicts and unknown capability names.
- Tests: one fail-closed test per capability and level, a tighten test, a loosen-with and loosen-without-`basis` test, an alias-conflict test, a determinism diff, and the existing no-collection-names grep extended to the new code.
- Docs: the `folk` skill (the section and the table), plus annotations on `collection-curation.md` and `reference-images.md` pointing here.

**Deferred:** any `define: agent` write path (Decision 5, pending its stop-and-ask). Until it is answered, `define` is emitted and readable but nothing in folk acts on it.

## Open questions for a human

1. **Decision 5:** may `define: agent` ever let a machine write curated sections directly, even narrowly? Or should folk keep "machine proposes, human accepts" everywhere, with `define` only telling consumers how much review the proposals need?
2. **Real-person ceilings:** should a real-person collection be able to grant `likeness: agent` or `speak_as: agent` *by collection default* at all? Or only per entity with a `basis:`? `reference-images.md` already flags "no, forever" as a coherent answer for likeness at the collection level.
3. **The capability list:** are these five the right ones? Leaving out `speak_as` would keep this purely about depiction. Including it makes persona agents first-class consumers of the same gate.
4. **Is `basis:` enough?** Should loosening for a real person also require it to be dated, or to cite a journal event, so the consent has a record in the "what happened" authority rather than only in a curated line?
