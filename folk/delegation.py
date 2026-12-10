"""Delegation -- how much a machine may do with an entity (docs/design/delegation.md).

folk *states* each entity's delegation; consumers *enforce* it. This module is
the pure, deterministic half: no file I/O, no LLM, no clock. config.py feeds it
a collection's parsed COLLECTION.json, person.py feeds it a file's
`## Delegation` lines, and the result is the same dict for every consumer.

Three capabilities (Decision 1), a closed list -- a new one is a new spec:
  mint    may a machine create a file for an entity in this collection?
  define  may a machine write the entity's curated sections?
  depict  may a machine generate works that represent the entity, and
          approve them itself?

Three levels, ordered none < human < agent (Decision 2). Every capability
defaults to `human`; absent, misspelled or unknown values resolve to `human`,
never to `agent` or `none` -- a typo must neither grant power nor forbid what a
human approved.
"""

CAPABILITIES = ("mint", "define", "depict")

NONE = "none"
HUMAN = "human"
AGENT = "agent"
LEVELS = (NONE, HUMAN, AGENT)
_RANK = {level: i for i, level in enumerate(LEVELS)}

DEFAULT_LEVEL = HUMAN
BASIS = "basis"

# Capabilities that only a collection may set: `mint` concerns an entity that
# does not exist yet, so a file cannot carry it (Decision 1).
COLLECTION_ONLY = frozenset({"mint"})

# The legacy `curation` key (docs/design/collection-curation.md) is an alias
# for `delegation.mint` (Decision 6). It only ever had two values.
_CURATION_TO_MINT = {"agent": AGENT, "human": HUMAN}


def defaults():
    """Every capability at the default level -- a fresh dict each call."""
    return {cap: DEFAULT_LEVEL for cap in CAPABILITIES}


def rank(level):
    return _RANK[level]


def most_restrictive(*levels):
    return min(levels, key=rank)


def _level(value):
    """A raw value as a known level, or None when it is not one."""
    return value if isinstance(value, str) and value in _RANK else None


def collection_defaults(data):
    """Resolve a parsed COLLECTION.json document to (levels, issues).

    `data` is whatever json.loads produced, or None when the file was absent or
    unreadable. `levels` always holds exactly the three capabilities, each a
    known level. `issues` is a list of human-readable strings for
    `folk index --verify`: unknown capability names, unknown values, and a
    `curation`/`delegation.mint` disagreement (resolved to the more
    restrictive of the two).
    """
    levels = defaults()
    issues = []
    if not isinstance(data, dict):
        return levels, issues

    block = data.get("delegation")
    if block is not None and not isinstance(block, dict):
        issues.append("`delegation` is not an object; every capability resolves to human")
        block = None
    block = block or {}

    for key in sorted(block):
        if key not in CAPABILITIES:
            issues.append(f"unknown capability {key!r} in `delegation` (known: {', '.join(CAPABILITIES)})")
            continue
        level = _level(block[key])
        if level is None:
            issues.append(f"`delegation.{key}`: unknown level {block[key]!r}; resolves to human")
            level = HUMAN
        levels[key] = level

    if "curation" in data:
        alias = _CURATION_TO_MINT.get(data["curation"]) if isinstance(data["curation"], str) else None
        if alias is None:
            # Unknown curation values were always `human` (fail closed);
            # unchanged, and only worth a report when it contradicts the new key.
            alias = HUMAN
        if "mint" in block:
            if alias != levels["mint"]:
                resolved = most_restrictive(alias, levels["mint"])
                issues.append(
                    f"`curation` ({data['curation']!r}) and `delegation.mint` ({block['mint']!r}) "
                    f"disagree; the more restrictive, {resolved!r}, applies")
                levels["mint"] = resolved
        else:
            levels["mint"] = alias

    return levels, issues


def parse_section(lines):
    """Parse `## Delegation` body lines into (entries, basis, issues).

    `- label: value` per line, the existing convention. `entries` maps each
    capability named in the section to its raw string value, in file order;
    a capability named twice keeps the more restrictive value (reported).
    `basis` is the free-text justification, "" when absent. Lines that are not
    `- label: value` are ignored, as everywhere else in a person file.
    """
    entries = {}
    basis = ""
    issues = []
    for line in lines:
        stripped = line.strip()
        if not stripped.startswith("-"):
            continue
        label, sep, value = stripped.lstrip("-").strip().partition(":")
        if not sep:
            continue
        label = label.strip().lower()
        value = value.strip()
        if label == BASIS:
            basis = value
            continue
        if label not in CAPABILITIES:
            issues.append(f"unknown capability {label!r} in ## Delegation (known: {', '.join(CAPABILITIES)})")
            continue
        if label in entries:
            issues.append(f"{label!r} is set more than once in ## Delegation; the more restrictive applies")
            prev = _level(entries[label].lower()) or HUMAN
            new = _level(value.lower()) or HUMAN
            if rank(new) >= rank(prev):
                continue
        entries[label] = value
    return entries, basis, issues


def resolve(collection_levels, section_lines):
    """Resolve one entity's delegation: its collection's defaults, then its own
    `## Delegation` override (Decision 3). Returns (result, issues).

    `result` always holds the three capabilities; it also holds `basis` when a
    loosening used one. Rules:

      * tightening (a level below the collection default) always applies;
      * loosening (a level above it) applies only with a non-empty `basis:`,
        otherwise it is ignored and reported;
      * an unknown value is read as `human`, then goes through the same two
        rules -- so it can tighten an `agent` default but never loosen a
        `none` one without a basis;
      * `mint` is collection-only: a file setting it is ignored and reported.
    """
    result = {cap: collection_levels[cap] for cap in CAPABILITIES}
    entries, basis, issues = parse_section(section_lines)
    used_basis = False
    for cap, raw in entries.items():
        if cap in COLLECTION_ONLY:
            issues.append(f"`{cap}` can only be set in COLLECTION.json; ignored in ## Delegation")
            continue
        level = _level(raw.lower())
        if level is None:
            issues.append(f"`{cap}`: unknown level {raw!r} in ## Delegation; read as human")
            level = HUMAN
        default = collection_levels[cap]
        if rank(level) <= rank(default):
            result[cap] = level
        elif basis:
            result[cap] = level
            used_basis = True
        else:
            issues.append(
                f"`{cap}: {level}` raises the collection default ({default}) without a `basis:` line; ignored")
    if used_basis:
        result[BASIS] = basis
    return result, issues


def regrants_define(section_lines):
    """True when a file's own `## Delegation` explicitly grants `define: agent`
    with a non-empty `basis:` -- a human handing a file they edited back to the
    machine writer (Decision 5, "A human's edit wins").
    """
    entries, basis, _issues = parse_section(section_lines)
    return bool(basis) and entries.get("define", "").lower() == AGENT
