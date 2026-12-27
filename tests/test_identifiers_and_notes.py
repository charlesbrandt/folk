"""`## Identifiers` lookup and notes on associations."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from folk import config, graph, journal, person  # noqa: E402

FILE = """# {name}

## Associations
- [A Book](work:a-book) — appears_in
  - note: waits at the door
- [Sam](person:sam) — knows

## Identifiers
- staff dir: 12345
"""


class _Case(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _person(self, collection, slug, text=None):
        folder = self.tmp / collection / slug[0] / slug
        folder.mkdir(parents=True)
        path = folder / f"{slug}.md"
        path.write_text(text or FILE.format(name=slug.title()), encoding="utf-8")
        return path

    def _find(self, query, *collections):
        mapping = {c: str(self.tmp / c) for c in collections}
        with mock.patch.object(config, "load_collections", return_value=mapping):
            return graph.find_by_identifier(query)


class TestNotes(_Case):

    def test_note_belongs_to_the_association_above_it(self):
        info = person.show_person(self._person("one", "ada"))
        self.assertEqual([(a["name"], a.get("note")) for a in info["associations"]],
                         [("A Book", "waits at the door"), ("Sam", None)])

    def test_note_reaches_the_triple(self):
        self._person("one", "ada")
        triples = journal._person_triples(self.tmp / "one", "one")
        self.assertEqual([t.get("note") for t in triples if t["p"] != "tagged"],
                         ["waits at the door", None])

    def test_note_survives_a_later_link(self):
        path = self._person("one", "ada")
        person._append_association(path, "Bo", "knows")
        info = person.show_person(path)
        self.assertEqual(info["associations"][0]["note"], "waits at the door")
        self.assertEqual(len(info["associations"]), 3)


class TestIdentifiers(_Case):

    def test_exact_case_insensitive_match(self):
        self._person("one", "ada")
        self.assertEqual(self._find("Staff Dir:12345", "one"),
                         [{"slug": "ada", "name": "Ada", "collection": "one"}])
        self.assertEqual(self._find("staff dir:1234", "one"), [])

    def test_two_people_with_one_identifier_are_both_reported(self):
        self._person("one", "ada")
        self._person("two", "bo")
        self.assertEqual(len(self._find("staff dir:12345", "one", "two")), 2)

    def test_one_entity_linked_into_two_collections_counts_once(self):
        path = self._person("one", "ada")
        link = self.tmp / "two" / "a"
        link.mkdir(parents=True)
        (link / "ada").symlink_to(path.parent)
        self.assertEqual(len(self._find("staff dir:12345", "one", "two")), 1)

    def test_malformed_query(self):
        with self.assertRaises(ValueError):
            self._find("12345", "one")


if __name__ == "__main__":
    unittest.main()
