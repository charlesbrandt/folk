"""Tests for per-entity delegation (docs/design/delegation.md).

Covers the spec's v1 test list: fail-closed resolution per capability and
level, tightening, loosening with and without `basis:`, the `curation` alias
and its conflicts, the `define` write path and each of its refusals, the
resolved answer in every render form, determinism, and `folk index --verify`.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from folk import config, delegation, locus, person, render, triples

REPO = Path(__file__).resolve().parent.parent


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class _CollectionCase(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.coll = self.tmp / "collection"
        self.coll.mkdir()

    def _descriptor(self, obj_or_text):
        text = obj_or_text if isinstance(obj_or_text, str) else json.dumps(obj_or_text)
        _write(self.coll / config.COLLECTION_DESCRIPTOR_FILE, text)

    def _person(self, slug, text):
        return _write(self.coll / slug[0] / slug / f"{slug}.md", text)

    def _resolve(self, fpath):
        return person.resolve_delegation(fpath)


class TestCollectionDefaults(_CollectionCase):

    def test_every_capability_defaults_to_human(self):
        self.assertEqual(config.load_collection_descriptor(self.coll)["delegation"],
                         {"mint": "human", "define": "human", "depict": "human"})

    def test_each_capability_and_level_resolves_as_written(self):
        for cap in delegation.CAPABILITIES:
            for level in delegation.LEVELS:
                with self.subTest(cap=cap, level=level):
                    self._descriptor({"delegation": {cap: level}})
                    levels = config.load_collection_descriptor(self.coll)["delegation"]
                    self.assertEqual(levels[cap], level)
                    for other in set(delegation.CAPABILITIES) - {cap}:
                        self.assertEqual(levels[other], "human")

    def test_unknown_or_misspelled_values_fail_closed_to_human_per_capability(self):
        for cap in delegation.CAPABILITIES:
            for bad in ("Agent", "agnet", " agent", "", None, True, 3, ["agent"], "nobody"):
                with self.subTest(cap=cap, bad=bad):
                    self._descriptor({"delegation": {cap: bad}})
                    self.assertEqual(config.load_collection_descriptor(self.coll)["delegation"][cap], "human")
                    self.assertTrue(config.collection_descriptor_issues(self.coll))

    def test_unreadable_documents_fail_closed(self):
        for doc in ("", "{", "null", "[]", '{"delegation": "agent"}', '{"delegation": ["agent"]}'):
            with self.subTest(doc=doc):
                self._descriptor(doc)
                self.assertEqual(config.load_collection_descriptor(self.coll)["delegation"],
                                 delegation.defaults())

    def test_unknown_capability_is_ignored_and_reported(self):
        self._descriptor({"delegation": {"speak_as": "agent", "likeness": "agent"}})
        self.assertEqual(config.load_collection_descriptor(self.coll)["delegation"], delegation.defaults())
        issues = config.collection_descriptor_issues(self.coll)
        self.assertEqual(len(issues), 2)
        self.assertTrue(all("unknown capability" in i for i in issues))

    def test_absent_descriptor_reports_nothing(self):
        self.assertEqual(config.collection_descriptor_issues(self.coll), [])


class TestCurationAlias(_CollectionCase):
    """Decision 6: `curation` reads as `delegation.mint`."""

    def test_curation_agent_reads_as_mint_agent(self):
        self._descriptor({"curation": "agent"})
        d = config.load_collection_descriptor(self.coll)
        self.assertEqual(d["delegation"]["mint"], "agent")
        self.assertEqual(d["curation"], "agent")
        self.assertEqual(config.collection_descriptor_issues(self.coll), [])

    def test_delegation_mint_sets_curation(self):
        self._descriptor({"delegation": {"mint": "agent"}})
        self.assertEqual(config.load_collection_descriptor(self.coll)["curation"], "agent")

    def test_agreeing_forms_report_nothing(self):
        self._descriptor({"curation": "agent", "delegation": {"mint": "agent"}})
        self.assertEqual(config.load_collection_descriptor(self.coll)["delegation"]["mint"], "agent")
        self.assertEqual(config.collection_descriptor_issues(self.coll), [])

    def test_conflict_resolves_to_the_more_restrictive_and_is_reported(self):
        for curation, mint, expected in (("agent", "human", "human"), ("human", "agent", "human"),
                                         ("agent", "none", "none")):
            with self.subTest(curation=curation, mint=mint):
                self._descriptor({"curation": curation, "delegation": {"mint": mint}})
                d = config.load_collection_descriptor(self.coll)
                self.assertEqual(d["delegation"]["mint"], expected)
                self.assertEqual(d["curation"], "human")
                issues = config.collection_descriptor_issues(self.coll)
                self.assertEqual(len(issues), 1)
                self.assertIn("disagree", issues[0])

    def test_mint_none_refuses_agent_creation(self):
        self._descriptor({"delegation": {"mint": "none"}})
        with self.assertRaises(person.CurationRefused):
            person.create_person_file_as_agent(self.coll, "a-figure", "A Figure")


class TestPerEntityOverride(_CollectionCase):
    """Decision 3: tightening always applies; loosening needs a basis."""

    def test_no_section_takes_the_collection_default(self):
        self._descriptor({"delegation": {"depict": "agent", "define": "agent"}})
        f = self._person("a-figure", "# A Figure\n")
        result, issues = self._resolve(f)
        self.assertEqual(result, {"mint": "human", "define": "agent", "depict": "agent"})
        self.assertEqual(issues, [])

    def test_tightening_applies_without_basis(self):
        self._descriptor({"delegation": {"depict": "agent", "define": "agent"}})
        f = self._person("a-figure", "# A Figure\n\n## Delegation\n- depict: none\n- define: human\n")
        result, issues = self._resolve(f)
        self.assertEqual(result["depict"], "none")
        self.assertEqual(result["define"], "human")
        self.assertNotIn("basis", result)
        self.assertEqual(issues, [])

    def test_loosening_without_basis_is_ignored_and_reported(self):
        f = self._person("a-figure", "# A Figure\n\n## Delegation\n- depict: agent\n")
        result, issues = self._resolve(f)
        self.assertEqual(result["depict"], "human")
        self.assertEqual(len(issues), 1)
        self.assertIn("without a `basis:`", issues[0])

    def test_empty_basis_does_not_count(self):
        f = self._person("a-figure", "# A Figure\n\n## Delegation\n- depict: agent\n- basis:   \n")
        result, _issues = self._resolve(f)
        self.assertEqual(result["depict"], "human")

    def test_loosening_with_basis_applies_and_emits_the_basis(self):
        f = self._person("a-figure",
                         "# A Figure\n\n## Delegation\n- depict: agent\n- basis: asked to appear in generated work\n")
        result, issues = self._resolve(f)
        self.assertEqual(result["depict"], "agent")
        self.assertEqual(result["basis"], "asked to appear in generated work")
        self.assertEqual(issues, [])

    def test_basis_is_emitted_only_when_a_loosening_used_it(self):
        f = self._person("a-figure", "# A Figure\n\n## Delegation\n- depict: none\n- basis: a note\n")
        result, _issues = self._resolve(f)
        self.assertNotIn("basis", result)

    def test_unknown_file_value_tightens_agent_to_human(self):
        self._descriptor({"delegation": {"depict": "agent"}})
        f = self._person("a-figure", "# A Figure\n\n## Delegation\n- depict: nope\n")
        result, issues = self._resolve(f)
        self.assertEqual(result["depict"], "human")
        self.assertTrue(any("unknown level" in i for i in issues))

    def test_unknown_file_value_cannot_loosen_none(self):
        self._descriptor({"delegation": {"depict": "none"}})
        f = self._person("a-figure", "# A Figure\n\n## Delegation\n- depict: nope\n")
        result, _issues = self._resolve(f)
        self.assertEqual(result["depict"], "none")

    def test_mint_in_a_file_is_ignored_and_reported(self):
        f = self._person("a-figure", "# A Figure\n\n## Delegation\n- mint: agent\n- basis: x\n")
        result, issues = self._resolve(f)
        self.assertEqual(result["mint"], "human")
        self.assertTrue(any("COLLECTION.json" in i for i in issues))

    def test_unknown_capability_in_a_file_is_reported(self):
        f = self._person("a-figure", "# A Figure\n\n## Delegation\n- speak_as: none\n")
        _result, issues = self._resolve(f)
        self.assertTrue(any("unknown capability" in i for i in issues))

    def test_duplicate_keeps_the_more_restrictive(self):
        f = self._person("a-figure", "# A Figure\n\n## Delegation\n- depict: human\n- depict: none\n- depict: agent\n- basis: x\n")
        result, issues = self._resolve(f)
        self.assertEqual(result["depict"], "none")
        self.assertTrue(any("more than once" in i for i in issues))

    def test_resolved_shape_is_always_three_known_levels(self):
        f = self._person("a-figure", "# A Figure\n\n## Delegation\nfree prose, not a list\n- : agent\n")
        result, _issues = self._resolve(f)
        self.assertEqual(set(result), set(delegation.CAPABILITIES))
        self.assertTrue(all(result[c] in delegation.LEVELS for c in delegation.CAPABILITIES))


class TestRenderEmitsDelegation(_CollectionCase):
    """Decision 4."""

    def setUp(self):
        super().setUp()
        self._descriptor({"delegation": {"define": "agent", "depict": "agent"}})
        self.f = self._person("a-figure", "# A Figure\n\nA bio.\n\n## Delegation\n- depict: none\n")

    def test_dream_json_carries_all_three(self):
        data = json.loads(render.render_dream_json(self.f))
        self.assertEqual(data["delegation"], {"mint": "human", "define": "agent", "depict": "none"})

    def test_dream_json_carries_basis_when_used(self):
        self._descriptor({})
        f = self._person("c-figure", "# C Figure\n\nA bio.\n\n## Delegation\n- depict: agent\n- basis: consented\n")
        data = json.loads(render.render_dream_json(f))
        self.assertEqual(data["delegation"]["depict"], "agent")
        self.assertEqual(data["delegation"]["basis"], "consented")

    def test_soul_has_a_delegation_section(self):
        text = render.render_soul(self.f)
        self.assertIn("## Delegation\n- mint: human\n- define: agent\n- depict: none\n", text)
        # The source's own ## Delegation lines are not echoed into the bio.
        self.assertEqual(text.count("## Delegation"), 1)

    def test_readable_dream_has_a_delegation_block(self):
        self.assertTrue(render.render_dream(self.f).endswith(
            "Delegation:\n- mint: human\n- define: agent\n- depict: none\n"))

    def test_deterministic(self):
        for fn in (render.render_dream_json, render.render_soul, render.render_dream):
            with self.subTest(fn=fn.__name__):
                self.assertEqual(fn(self.f), fn(self.f))

    def test_locus_without_a_registered_collection_resolves_human(self):
        f = _write(self.tmp / "loci" / "a-place" / "a-place.md", "# A Place\n\nSomewhere.\n")
        with mock.patch.object(config, "load_loci_roots", return_value=[]):
            data = json.loads(render.render_dream_json(f, is_locus=True))
        self.assertEqual(data["delegation"], delegation.defaults())

    def test_locus_takes_its_registered_collections_defaults(self):
        f = _write(self.coll / "loci" / "a-place" / "a-place.md", "# A Place\n\nSomewhere.\n")
        roots = [{"path": self.coll / "loci", "collection": "fiction"}]
        with mock.patch.object(config, "load_loci_roots", return_value=roots), \
             mock.patch.object(config, "load_collections", return_value={"fiction": str(self.coll)}):
            self.assertEqual(locus.collection_dir_for(f), self.coll)
            data = json.loads(render.render_dream_json(f, is_locus=True))
        self.assertEqual(data["delegation"]["depict"], "agent")


class TestAgentStamp(unittest.TestCase):

    def test_round_trip(self):
        text = person.stamp_agent_written("# A\n\nbio\n")
        self.assertTrue(person.is_agent_written(text))

    def test_any_edit_breaks_it(self):
        text = person.stamp_agent_written("# A\n\nbio\n")
        self.assertFalse(person.is_agent_written(text.replace("bio", "bio, edited")))

    def test_trailing_whitespace_does_not(self):
        text = person.stamp_agent_written("# A\n\nbio\n")
        self.assertTrue(person.is_agent_written(text + "\n\n"))

    def test_missing_or_duplicated_stamp_is_human(self):
        self.assertFalse(person.is_agent_written("# A\n\nbio\n"))
        text = person.stamp_agent_written("# A\n\nbio\n")
        stamp = text.strip().splitlines()[-1]
        self.assertFalse(person.is_agent_written(text + stamp + "\n"))

    def test_stamp_is_invisible_to_parsers(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        f = _write(tmp / "a" / "a" / "a.md", person.stamp_agent_written("# A\n\nbio\n\n## Tags\nx\n"))
        info = person.show_person(f)
        self.assertEqual(info["bio"], "bio")
        self.assertEqual(info["tags"], ["x"])
        self.assertNotIn("folk:agent-written", render.render_soul(f))


class TestDefineWritePath(_CollectionCase):
    """Decision 5."""

    def setUp(self):
        super().setUp()
        self._descriptor({"delegation": {"mint": "agent", "define": "agent"}})

    def _minted(self, slug="a-figure"):
        return person.create_person_file_as_agent(self.coll, slug, "A Figure", body="First pass.")

    def test_minted_file_can_be_defined(self):
        f = self._minted()
        person.define_section_as_agent(f, "appearance", "- build: tall\n- hair: dark")
        text = f.read_text(encoding="utf-8")
        self.assertTrue(person.is_agent_written(text))
        info = person.show_person(f)
        self.assertEqual(info["appearance"]["labels"],
                         [{"label": "build", "value": "tall"}, {"label": "hair", "value": "dark"}])
        self.assertEqual(info["bio"], "First pass.")

    def test_rewrites_replace_rather_than_append(self):
        f = self._minted()
        person.define_section_as_agent(f, "voice", "quiet")
        person.define_section_as_agent(f, "voice", "loud")
        self.assertEqual(person.show_person(f)["voice"], "loud")
        self.assertEqual(f.read_text(encoding="utf-8").count("## Voice"), 1)

    def test_description_replaces_the_bio_and_keeps_sections(self):
        f = self._minted()
        person.define_section_as_agent(f, "archetype", "the witness")
        person.define_section_as_agent(f, "description", "Second pass.")
        info = person.show_person(f)
        self.assertEqual(info["bio"], "Second pass.")
        self.assertEqual(info["archetype"], "the witness")

    def test_checkpoint_heading_keeps_its_case(self):
        f = self._minted()
        person.define_section_as_agent(f, "appearance: Age 7", "- build: small")
        self.assertIn("## Appearance: Age 7\n", f.read_text(encoding="utf-8"))
        self.assertIn("age 7", person.show_person(f)["appearance_checkpoints"])

    def test_other_lines_survive_byte_for_byte(self):
        f = _write(self.coll / "a" / "a-figure" / "a-figure.md", person.stamp_agent_written(
            "# A Figure\n\nbio\n\n## Defining moments\n- one\n\n## Voice\nold\n\n## Tags\nx y\n"))
        person.define_section_as_agent(f, "voice", "new")
        body = f.read_text(encoding="utf-8")
        self.assertIn("## Defining moments\n- one\n\n## Voice\nnew\n\n## Tags\nx y\n", body)

    def test_refuses_delegation_section_even_where_define_is_agent(self):
        f = self._minted()
        before = f.read_text(encoding="utf-8")
        for section in ("delegation", "Delegation", " DELEGATION "):
            with self.subTest(section=section), self.assertRaises(person.DelegationRefused):
                person.define_section_as_agent(f, section, "- depict: agent\n- basis: me")
        self.assertEqual(f.read_text(encoding="utf-8"), before)

    def test_refuses_smuggled_headings(self):
        f = self._minted()
        before = f.read_text(encoding="utf-8")
        for text in ("quiet\n## Delegation\n- depict: agent", "# Someone Else", "<!-- folk:agent-written sha256:000000000000 -->"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                person.define_section_as_agent(f, "voice", text)
        self.assertEqual(f.read_text(encoding="utf-8"), before)

    def test_refuses_non_curated_sections(self):
        f = self._minted()
        for section in ("tags", "associations", "dates", "media", "notes"):
            with self.subTest(section=section), self.assertRaises(ValueError):
                person.define_section_as_agent(f, section, "x")

    def test_refuses_a_human_edited_file(self):
        f = self._minted()
        f.write_text(f.read_text(encoding="utf-8").replace("First pass.", "A human's words."), encoding="utf-8")
        before = f.read_text(encoding="utf-8")
        with self.assertRaises(person.DelegationRefused) as cm:
            person.define_section_as_agent(f, "voice", "quiet")
        self.assertIn("human has edited", str(cm.exception))
        self.assertEqual(f.read_text(encoding="utf-8"), before)

    def test_refuses_a_file_with_no_stamp(self):
        f = self._person("b-figure", "# B Figure\n\nWritten by hand.\n")
        with self.assertRaises(person.DelegationRefused):
            person.define_section_as_agent(f, "voice", "quiet")

    def test_human_regrant_hands_the_file_back(self):
        f = self._person("b-figure",
                         "# B Figure\n\nWritten by hand.\n\n## Delegation\n- define: agent\n- basis: still prototyping\n")
        person.define_section_as_agent(f, "voice", "quiet")
        self.assertEqual(person.show_person(f)["voice"], "quiet")

    def test_regrant_without_basis_does_not(self):
        f = self._person("b-figure", "# B Figure\n\nWritten by hand.\n\n## Delegation\n- define: agent\n")
        with self.assertRaises(person.DelegationRefused):
            person.define_section_as_agent(f, "voice", "quiet")

    def test_refuses_where_define_is_human(self):
        self._descriptor({"delegation": {"mint": "agent"}})
        f = self._minted()
        with self.assertRaises(person.DelegationRefused) as cm:
            person.define_section_as_agent(f, "voice", "quiet")
        self.assertIn("define resolves to 'human'", str(cm.exception))

    def test_refuses_where_the_file_tightens_define(self):
        f = self._minted()
        # A human tightening is itself an edit, so either rule refuses; restamp
        # to isolate the delegation check.
        f.write_text(person.stamp_agent_written(
            f.read_text(encoding="utf-8") + "\n## Delegation\n- define: human\n"), encoding="utf-8")
        with self.assertRaises(person.DelegationRefused) as cm:
            person.define_section_as_agent(f, "voice", "quiet")
        self.assertIn("define resolves to 'human'", str(cm.exception))

    def test_a_folk_command_rewrite_counts_as_a_human_edit(self):
        f = self._minted()
        person.add_tag(self.coll, "a-figure", "x")
        with self.assertRaises(person.DelegationRefused):
            person.define_section_as_agent(f, "voice", "quiet")

    def test_cli_exits_2_on_refusal_and_0_on_success(self):
        f = self._person("b-figure", "# B Figure\n\nWritten by hand.\n")
        env = {**os.environ, "PYTHONPATH": str(REPO)}
        cmd = [sys.executable, "-m", "folk", "-d", str(self.coll), "define", "person:b-figure", "voice", "--text", "q"]
        r = subprocess.run(cmd, capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("refused", r.stderr)
        self._minted("c-figure")
        cmd[cmd.index("person:b-figure")] = "person:c-figure"
        r = subprocess.run(cmd, input="", capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)


class TestVerifyReportsDelegation(_CollectionCase):

    def test_reports_ignored_loosening_alias_conflict_and_unknown_names(self):
        self._descriptor({"curation": "agent", "delegation": {"mint": "human", "speak_as": "agent"}})
        self._person("a-figure", "# A Figure\n\n## Delegation\n- depict: agent\n")
        self._person("b-figure", "# B Figure\n\n## Delegation\n- depict: none\n")
        with mock.patch.object(config, "load_collections", return_value={}), \
             mock.patch.object(config, "load_loci_roots", return_value=[]):
            issues = triples.delegation_issues(self.coll)
        joined = "\n".join(issues)
        self.assertEqual(len(issues), 3, joined)
        self.assertIn("disagree", joined)
        self.assertIn("'speak_as'", joined)
        self.assertIn("a-figure.md: `depict: agent` raises", joined)
        self.assertNotIn("b-figure", joined)

    def test_clean_collection_reports_nothing(self):
        self._person("a-figure", "# A Figure\n")
        with mock.patch.object(config, "load_collections", return_value={}), \
             mock.patch.object(config, "load_loci_roots", return_value=[]):
            self.assertEqual(triples.delegation_issues(self.coll), [])


if __name__ == "__main__":
    unittest.main()
