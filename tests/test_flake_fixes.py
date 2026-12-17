"""Guards for two flakes seen on four-core runners."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAY = (ROOT / "ansible/playbooks/vm-quickstart.yml").read_text()
XIO = (ROOT / "ansible/playbooks/roles/rocm_xio_setup/files/xio-tests.sh").read_text()


class RdmaCalibration(unittest.TestCase):
    def test_both_sides_of_the_default_test_pass_dash_f(self):
        lines = re.findall(r"/usr/bin/ib_send_bw -d \{\{ quickstart_ib_device \}\}(.*)", PLAY)
        self.assertEqual(len(lines), 2)
        for rest in lines:
            self.assertIn("-F", rest.split())


class XioStarvation(unittest.TestCase):
    def test_examples_are_built_before_the_ctest_stage_counts(self):
        pre = XIO.index("-R '^example-'")
        self.assertLess(XIO.index("cmake --build"), pre)
        self.assertLess(pre, XIO.index('ctest_ ctest 1800'))

    def test_the_nvme_io_timeout_is_raised_before_the_drive_is_bound_again(self):
        t = XIO.index("nvme_core/parameters/io_timeout")
        self.assertLess(t, XIO.index("drivers/nvme/unbind"))


if __name__ == "__main__":
    unittest.main()
