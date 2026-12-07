"""Render the internal ROP of the AX SVG / CAD / ILDA exporters headless.
Run under hython; skipped under plain Python."""
import os
import shutil
import struct
import tempfile
import unittest

try:
    import hou
except ImportError:
    hou = None

OTLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "otls")

try:
    import OCP  # noqa: F401
    HAVE_OCP = True
except ImportError:
    HAVE_OCP = False


def set_parm(node, name, value):
    """Set a parm, dropping a default expression such as $FSTART first."""
    parm = node.parm(name)
    parm.deleteAllKeyframes()
    parm.set(value)


def ilda_headers(path):
    """(num_records, frame_index, total_frames) for every header in an .ild file."""
    with open(path, "rb") as f:
        data = f.read()
    out, pos = [], 0
    while pos < len(data):
        assert data[pos:pos + 4] == b"ILDA", "bad header at %d" % pos
        num, idx, total = struct.unpack(">HHH", data[pos + 24:pos + 30])
        out.append((num, idx, total))
        pos += 32 + num * 8
    return out


@unittest.skipIf(hou is None, "needs hython")
class ExporterRopTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for name in ("AX_svg_exporter", "AX_CAD_exporter", "AX_ilda_exporter"):
            hou.hda.installFile(os.path.join(OTLS, name + ".hdalc"))

    def setUp(self):
        hou.hipFile.clear(suppress_save_prompt=True)
        self.tmp = tempfile.mkdtemp()
        self.geo = hou.node("/obj").createNode("geo")
        circle = self.geo.createNode("circle")
        circle.parm("type").set(1)  # polygon, closed
        line = self.geo.createNode("line")  # open polyline
        merge = self.geo.createNode("merge")
        merge.setInput(0, circle)
        merge.setInput(1, line)
        self.src = merge

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def exporter(self, type_name):
        node = self.geo.createNode(type_name)
        node.setInput(0, self.src)
        self.assertIsNotNone(node.node("ropnet1/render"), "internal ROP missing")
        return node

    def test_svg_sequence(self):
        node = self.exporter("AX::AX_SVG_exporter::1.0")
        node.parm("export_file").set(os.path.join(self.tmp, "out.$F.svg").replace("\\", "/"))
        node.parm("trange").set(1)
        set_parm(node, "f1", 1)
        set_parm(node, "f2", 3)
        node.node("ropnet1/render").render()
        files = sorted(os.listdir(self.tmp))
        self.assertEqual(files, ["out.1.svg", "out.2.svg", "out.3.svg"])
        for f in files:
            with open(os.path.join(self.tmp, f)) as fh:
                text = fh.read()
            self.assertIn("<svg", text)
            self.assertIn("<polygon", text)
            self.assertIn("<polyline", text)

    def test_ilda_sequence(self):
        node = self.exporter("AX::AX_ILDA_exporter::1.0")
        path = os.path.join(self.tmp, "out.ild").replace("\\", "/")
        node.parm("file_path").set(path)
        node.parm("trange").set(1)
        set_parm(node, "f1", 1)
        set_parm(node, "f2", 3)
        node.node("ropnet1/render").render()
        headers = ilda_headers(path)
        self.assertEqual(len(headers), 4)
        self.assertEqual([h[1] for h in headers], [0, 1, 2, 3])
        self.assertTrue(all(h[2] == 3 for h in headers))
        self.assertTrue(all(h[0] > 0 for h in headers[:3]))
        self.assertEqual(headers[3][0], 0)

    def test_ilda_mode1(self):
        node = self.exporter("AX::AX_ILDA_exporter::1.0")
        path = os.path.join(self.tmp, "opt.ild").replace("\\", "/")
        node.parm("file_path").set(path)
        node.parm("mode").set(1)
        node.node("ropnet1/render").render()
        headers = ilda_headers(path)
        self.assertEqual(len(headers), 2)
        self.assertGreater(headers[0][0], 0)

    @unittest.skipUnless(HAVE_OCP, "cadquery-ocp not installed")
    def test_cad_single_frame(self):
        box = self.geo.createNode("box")
        node = self.geo.createNode("AX::AX_CAD_exporter::1.0")
        node.setInput(0, box)
        path = os.path.join(self.tmp, "out.$F.step").replace("\\", "/")
        node.parm("export_file").set(path)
        node.node("ropnet1/render").render()
        written = [f for f in os.listdir(self.tmp) if f.endswith(".step")]
        self.assertEqual(len(written), 1)
        with open(os.path.join(self.tmp, written[0])) as f:
            self.assertTrue(f.readline().startswith("ISO-10303-21"))

    def test_missing_output_fails(self):
        for type_name, parm in (("AX::AX_SVG_exporter::1.0", "export_file"),
                                ("AX::AX_ILDA_exporter::1.0", "file_path")):
            node = self.exporter(type_name)
            node.parm(parm).set("")
            with self.assertRaises(hou.Error):
                node.node("ropnet1/render").render()
        self.assertEqual(os.listdir(self.tmp), [])


if __name__ == "__main__":
    unittest.main()
