"""Check the published data and negative controls without a firmware sample."""

import unittest
from tools.compare_paths import TARGETS, common_prefix, load_flags, load_trees, path_to


class ModelPaths(unittest.TestCase):
    def setUp(self):
        self.trees = load_trees()
        self.paths = [path_to(self.trees, target) for target in TARGETS]

    def test_selected_paths(self):
        self.assertEqual([len(p) for p in self.paths], [44, 47, 47])
        self.assertEqual(len(self.trees), 62)
        self.assertEqual(set(self.trees), set().union(*self.paths))
        prefix = common_prefix(self.paths)
        self.assertEqual((len(prefix), prefix[-1]), (38, "T118"))
        self.assertEqual(self.trees[prefix[-1]]["name"], "DA_NEUTRAL")

    def test_distinct_model_and_tree_identifiers(self):
        for leaf in ("T00F", "T0E3"):
            self.assertEqual(self.trees[leaf]["model"], "M00F")
        self.assertEqual(self.trees["T0DC"]["model"], "M05C")
        self.assertIn("T0DC", self.paths[1])
        self.assertEqual(self.paths[2][-2:], ["T117", "T133"])
        self.assertEqual(self.trees["T117"]["model"], "M0EC")
        self.assertEqual(self.trees["T133"]["model"], "M0F0")

    def test_dangling_parent(self):
        self.trees["T118"]["parent"] = "TFFF"
        with self.assertRaisesRegex(ValueError, "Unlisted"):
            path_to(self.trees, "T00F")

    def test_cycle(self):
        self.trees["T118"]["parent"] = "T117"
        with self.assertRaisesRegex(ValueError, "Cycle"):
            path_to(self.trees, "T133")

    def test_no_root(self):
        self.trees["T118"]["parent"] = ""
        with self.assertRaisesRegex(ValueError, "ROOT"):
            path_to(self.trees, "T0E3")

    def test_ordered_requests(self):
        flags = load_flags()
        ids = (0, 2, 3, 5, 9, 11)
        self.assertEqual(set(flags), {(x, y) for x in ids for y in ids})
        self.assertEqual((flags[2, 3], flags[3, 2]), (1, 0))
        self.assertEqual((flags[3, 3], flags[5, 5]), (0, 1))
        for i in (2, 3):
            self.assertEqual((flags[i, 5], flags[5, i]), (0, 0))


if __name__ == "__main__":
    unittest.main()
