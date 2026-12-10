"""NDJSON triple index -- a derived, deletable cache.

Each line: {"s": "subject:id", "p": "predicate", "o": "object:id|string",
            "tier": "human|observed|stated|interpreted|candidate",
            "col": "collection-name", "src": "...", "when": "...",
            "last_reinforced": "...", "reinforce_count": N, "note": "...",
            "superseded_by": "event-id|human"}

`reinforce_count` and `superseded_by` are optional, rebuild-derived fields
added by decay-and-supersession.md (Decision 3 / Scope) -- present only on
journal-sourced triples that were re-observed or lost a functional-predicate
slot, respectively. Never written by anything but journal.rebuild_index().

Nothing writes this file directly (CLAUDE.md invariant 2) -- it is written
only by journal.rebuild_index(), which replays person files (human tier)
and journal segments (everything else). See folk/journal.py.
"""

from . import journal

DEFAULT_INDEX = journal.INDEX_PATH


def query(subject=None, predicate=None, obj=None, tier=None, col=None):
    """Query the index. Any parameter can be None to wildcard."""
    records = journal.load_index(DEFAULT_INDEX)
    results = []
    for t in records:
        if subject and t.get("s") != subject:
            continue
        if predicate and t.get("p") != predicate:
            continue
        if obj and t.get("o") != obj:
            continue
        if tier and t.get("tier") != tier:
            continue
        if col and t.get("col") != col:
            continue
        results.append(t)
    return results


def index_rebuild():
    """Replay all configured collections' person files + all registered journal
    roots into the index. Returns (n_triples, n_suggestions, n_superseded).
    """
    return journal.rebuild_index()


def verify(collection_dir):
    """Check for broken references in the triple index. Returns list of issues."""
    from pathlib import Path
    from . import config
    from .person import _person_files, _read_heading

    known_persons = {}
    for _name, coll_dir in config.load_collections().items():
        for slug, fpath in _person_files(Path(coll_dir)):
            known_persons[slug] = _read_heading(fpath)
    for slug, fpath in _person_files(collection_dir):
        known_persons[slug] = _read_heading(fpath)

    issues = []
    for t in query():
        target = t.get("o", "")
        if not target.startswith("person:"):
            continue
        target_slug = target[len("person:"):]
        if target_slug not in known_persons:
            issues.append(f"{t.get('s')} --{t.get('p')}--> {target}: no such person file")

    issues.extend(delegation_issues(collection_dir))
    return issues


def delegation_issues(collection_dir=None):
    """Delegation problems across every registered collection (plus
    `collection_dir`, when it is not registered) and every registered loci
    root (docs/design/delegation.md, Scope): unknown capability names or
    levels, `curation`/`delegation.mint` conflicts, and loosenings ignored for
    want of a `basis:` line. Each issue names the file it is about.
    Deterministic order: collections, then loci roots, each sorted by path.
    """
    from pathlib import Path
    from . import config, locus
    from .person import _person_files, resolve_delegation

    dirs = {}
    for _name, coll_dir in config.load_collections().items():
        path = Path(coll_dir).expanduser()
        dirs.setdefault(str(path.resolve()), path)
    if collection_dir is not None:
        path = Path(collection_dir)
        dirs.setdefault(str(path.resolve()), path)

    issues = []
    for key in sorted(dirs):
        coll = dirs[key]
        if not coll.is_dir():
            continue
        for issue in config.collection_descriptor_issues(coll):
            issues.append(f"delegation: {coll / config.COLLECTION_DESCRIPTOR_FILE}: {issue}")
        for _slug, fpath in _person_files(coll):
            _result, file_issues = resolve_delegation(fpath, coll)
            issues.extend(f"delegation: {fpath}: {i}" for i in file_issues)

    roots = config.load_loci_roots()
    for root in roots:
        for _slug, fpath in locus._locus_files(root["path"]):
            _result, file_issues = resolve_delegation(fpath, locus.collection_dir_for(fpath, roots))
            issues.extend(f"delegation: {fpath}: {i}" for i in file_issues)
    return issues
