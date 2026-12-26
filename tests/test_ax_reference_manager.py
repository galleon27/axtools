"""Tests for scripts/python/ax_reference_manager.py.

Run with hython: hython -m unittest tests.test_ax_reference_manager
"""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

import hou

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "scripts", "python"))
import ax_reference_manager as rm  # noqa: E402


class SceneCase(unittest.TestCase):
    def setUp(self):
        hou.hipFile.clear(suppress_save_prompt=True)
        self.geo = hou.node("/obj").createNode("geo")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name.replace("\\", "/")

    def touch(self, *names):
        for name in names:
            path = os.path.join(self.dir, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "w").close()

    def file_node(self, path, name="file1"):
        node = self.geo.createNode("file", name)
        node.parm("file").set(path)
        return node

    def entries(self):
        return {e["key"]: e for e in rm.collect_nodes()}

    def entry(self, parm):
        return self.entries()[parm.path()]


class PathTests(SceneCase):
    def test_token_regex(self):
        for text in ("$F", "$F4", "${F4}", "$FF", "$T", "<UDIM>", "<udim>", "<UVTILE>", "%(UDIM)d"):
            self.assertTrue(rm.PATH_TOKEN_RE.fullmatch(text), text)
        for text in ("$FPS", "$FOO", "$TEMP", "$F4x"):
            self.assertIsNone(rm.PATH_TOKEN_RE.search(text), text)

    def test_expand_keeps_tokens(self):
        hip = hou.text.expandString("$HIP")
        self.assertEqual(rm.expand_keep_tokens("$HIP/a.$F4.<UDIM>.exr"), f"{hip}/a.$F4.<UDIM>.exr")
        self.assertEqual(rm.expand_keep_tokens("$FPS"), hou.text.expandString("$FPS"))
        self.assertEqual(rm.expand_keep_tokens("$HIPNAME$OS.$F", self.geo),
                         f"{hou.text.expandString('$HIPNAME')}{self.geo.name()}.$F")

    def test_exists(self):
        self.touch("a.0007.exr", "w.1002.exr", "n.beauty.exr", "br[1].0001.exr", "v.u1_v2.exr")
        for name in ("a.$F4.exr", "a.0007.exr", "w.<UDIM>.exr", "br[1].$F4.exr", "v.<UVTILE>.exr"):
            self.assertTrue(rm.path_exists(f"{self.dir}/{name}"), name)
        for name in ("n.$F4.exr", "b.$F4.exr", "a.0008.exr"):
            self.assertFalse(rm.path_exists(f"{self.dir}/{name}"), name)
        self.assertTrue(rm.path_exists("default.bgeo"))

    def test_file_check_matches_path_exists(self):
        self.touch("a.0007.exr", "w.1002.exr", "n.beauty.exr", "br[1].0001.exr", "v.u1_v2.exr",
                   "v2.0001.x3.exr", "neg.-5.exr", "plain.exr", "sub/s.0001.exr")
        names = ["a.$F4.exr", "a.0007.exr", "A.0007.EXR", "a.0008.exr", "w.<UDIM>.exr", "n.$F4.exr",
                 "br[1].$F4.exr", "v.<UVTILE>.exr", "v2.$F4.x3.exr", "v2.$F4.x4.exr", "v3.$F4.x3.exr",
                 "neg.$F.exr", "plain.exr", "sub", "sub/s.$F4.exr", "sub/t.exr", "gone/a.$F4.exr", "gone/b.exr"]
        paths = [f"{self.dir}/{n}" for n in names]
        check, found, end = rm.FileCheck(paths + paths), {}, time.time() + 20
        while not check.done and time.time() < end:
            found.update(check.take())
            time.sleep(0.01)
        self.assertEqual(found, {p: rm.path_exists(p) for p in paths})
        self.assertTrue(rm.FileCheck([]).done)

    def test_relative_and_repath(self):
        variables = [("JOB", "C:/proj/job"), ("HIP", "C:/proj")]
        self.assertEqual(rm.make_relative("c:/Proj/Job/a.$F4.exr", variables), "$JOB/a.$F4.exr")
        self.assertEqual(rm.make_relative("C:/proj/jobs/a.exr", variables), "$HIP/jobs/a.exr")
        self.assertIsNone(rm.make_relative("D:/a.exr", variables))
        self.assertEqual(rm.repath("C:/old/tex/a.<UDIM>.exr", "C:\\old\\", "$JOB"), "$JOB/tex/a.<UDIM>.exr")
        self.assertIsNone(rm.repath("C:/older/a.exr", "C:/old", "D:/new"))

    def test_retokenize(self):
        self.assertEqual(rm.retokenize("C:/x/w.<UDIM>.exr", "D:/y/w.1003.exr"), "D:/y/w.<UDIM>.exr")
        self.assertEqual(rm.retokenize("C:/x/w.<UDIM>.exr", "D:/y/z.1003.exr"), "D:/y/z.1003.exr")

    def test_replace_is_literal(self):
        rx = rm.wildcard_to_regex("$HIP")
        for new in ("S:\\Galerija", "C:\\textures"):
            self.assertEqual(rm.replace_literal(rx, new, "$HIP/a.exr"), new + "/a.exr")
        self.assertEqual(rm.replace_literal(rm.wildcard_to_regex("*"), "x", "abc"), "x")
        self.assertEqual(rm.replace_literal(rm.wildcard_to_regex("a?c"), "x", "ABC/d"), "x/d")

    def test_common_folder(self):
        self.assertEqual(rm.common_folder(["C:/a/b/1.exr", "C:/a/c/2.exr"]), "C:/a")
        self.assertEqual(rm.common_folder(["C:/a/1.exr", "D:/b/2.exr"]), "C:/a")


class ScanTests(SceneCase):
    def test_lop_references(self):
        stage = hou.node("/stage")
        for kind, count_parm in (("sublayer", "num_files"), ("reference", "num_files")):
            node = stage.createNode(kind)
            node.parm(count_parm).set(2)
            node.parm("filepath1").set("C:/no/a.usd")
            node.parm("filepath2").set("C:/no/b.usd")
            self.assertIn(node.parm("filepath2").path(), self.entries())
        light = stage.createNode("domelight")
        parm = next(p for p in light.parms()
                    if "texturefile" in p.name() and "control" not in p.name())
        parm.set("C:/no/sky.exr")
        self.assertIn(parm.path(), self.entries())

    def test_outputs(self):
        for kind, name in (("rop_geometry", "sopoutput"), ("rop_alembic", "filename"), ("filecache", "file")):
            entry = self.entry(self.geo.createNode(kind).parm(name))
            self.assertTrue(entry["is_output"], kind)
            self.assertFalse(rm.is_missing(entry))
        self.assertFalse(self.entry(self.file_node("C:/no/a.bgeo").parm("file"))["is_output"])

    def test_sequence_raw_is_kept(self):
        self.touch("a.0001.bgeo")
        entry = self.entry(self.file_node(f"{self.dir}/a.$F4.bgeo").parm("file"))
        self.assertTrue(entry["raw"].endswith("a.$F4.bgeo"))
        self.assertTrue(entry["expanded"].endswith("a.$F4.bgeo"))
        self.assertTrue(entry["exists"])


    def test_filter_wildcards_stay_in_one_field(self):
        blob = self.entry(self.file_node("C:/no/Tex/wood.exr", "geo_in").parm("file"))["_search_blob"]
        for text, expected in (("tex*.exr", True), ("WOOD", True), ("wo?d", True),
                               ("geo_in*.exr", False), ("w?d", False)):
            self.assertEqual(bool(rm.wildcard_to_regex(text).search(blob)), expected, text)


    def test_spare_file_parms(self):
        ctrl = self.geo.createNode("null", "ctrl")
        for name, default in (("image_sequence_a", ""), ("untouched", "C:/no/default.exr")):
            ctrl.addSpareParmTuple(hou.StringParmTemplate(
                name, name, 1, default_value=(default,), string_type=hou.stringParmType.FileReference))
        ctrl.parm("image_sequence_a").set("C:/no/a.$F4.jpg")
        entries = self.entries()
        self.assertIn(ctrl.parm("image_sequence_a").path(), entries)
        self.assertNotIn(ctrl.parm("untouched").path(), entries)

    def test_scan_avoids_blocking_call(self):
        # hou.fileReferences() can freeze Houdini for minutes in a real scene.
        self.file_node("C:/no/a.exr")
        with mock.patch.object(hou, "fileReferences", side_effect=AssertionError):
            self.assertEqual(len(rm.collect_nodes()), 1)

    def test_scan_survives_scene_changes(self):
        nodes = [self.file_node(f"C:/no/{i}.exr", f"n{i}") for i in range(5)]
        scan = rm.scan_nodes()
        first = next(e for e in scan if e)
        self.assertIsNone(first["exists"])
        for node in nodes[1:]:
            node.destroy()
        self.assertEqual([e for e in scan if e], [])


class EditTests(SceneCase):
    def test_channel_reference_edits_source_once(self):
        source = self.file_node("C:/no/a.bgeo").parm("file")
        linked = self.geo.createNode("file", "linked").parm("file")
        linked.set(source)
        entries = self.entries()
        pair = [entries[source.path()], entries[linked.path()]]
        self.assertEqual(pair[1]["raw"], "C:/no/a.bgeo")
        self.assertEqual(rm.apply_path_changes([(e, "C:/no/b.bgeo") for e in pair], "t"), (1, []))
        self.assertEqual(source.unexpandedString(), "C:/no/b.bgeo")
        self.assertEqual(linked.eval(), "C:/no/b.bgeo")

    def test_unwritable_parms_are_reported(self):
        expr = self.file_node("", "expr").parm("file")
        expr.setExpression('strcat("C:/no/", "a.bgeo")')
        tick = self.file_node('`strcat("C:/no/", "b.bgeo")`', "tick").parm("file")
        locked = self.file_node("C:/no/c.bgeo", "locked").parm("file")
        locked.lock(True)
        entries = self.entries()
        targets = [entries[p.path()] for p in (expr, tick, locked)]
        count, failures = rm.apply_path_changes([(e, "C:/new.bgeo") for e in targets], "t")
        self.assertEqual((count, len(failures)), (0, 3))

        # Locked or deleted after the scan
        late = self.file_node("C:/no/d.bgeo", "late")
        gone = self.file_node("C:/no/e.bgeo", "gone")
        targets = [self.entry(late.parm("file")), self.entry(gone.parm("file"))]
        late.parm("file").lock(True)
        gone.destroy()
        count, failures = rm.apply_path_changes([(e, "C:/new.bgeo") for e in targets], "t")
        self.assertEqual((count, [r for _, r in failures]),
                         (0, ["Parameter is locked or read-only", "Node was deleted"]))

    def test_one_undo(self):
        parms = [self.file_node(f"C:/no/{i}.bgeo", f"f{i}").parm("file") for i in range(3)]
        entries = self.entries()
        rm.apply_path_changes([(entries[p.path()], "C:/new.bgeo") for p in parms], "t")
        hou.undos.performUndo()
        self.assertEqual([p.eval() for p in parms], [f"C:/no/{i}.bgeo" for i in range(3)])


class SearchTests(SceneCase):
    def test_search(self):
        self.touch("x/a.0001.bgeo", "x/a.0002.bgeo", "y/a.0001.bgeo", "x/Wood-Dark.bgeo", "x/b.bgeo")
        parms = [self.file_node(f"C:/no/{n}", f"f{i}").parm("file")
                 for i, n in enumerate(("a.$F4.bgeo", "wood_dark.bgeo", "b.bgeo", "none.bgeo"))]
        entries = self.entries()
        targets = [entries[p.path()] for p in parms]
        found = [sorted(c) for _, c in rm.search_directory(self.dir, targets)]
        self.assertEqual(found, [[f"{self.dir}/x/a.$F4.bgeo", f"{self.dir}/y/a.$F4.bgeo"],
                                 [f"{self.dir}/x/Wood-Dark.bgeo"], [f"{self.dir}/x/b.bgeo"], []])
        self.assertIsNone(rm.search_directory(self.dir, targets, lambda n: False))


if __name__ == "__main__":
    unittest.main()
