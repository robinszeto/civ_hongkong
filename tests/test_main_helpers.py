"""The build-planning helpers in pipeline/__main__ (staleness inputs)."""

import unittest
from pathlib import Path

from pipeline import __main__ as m
from pipeline.build import BUILDERS

ROOT = Path(__file__).resolve().parents[1]


class HelperFilesTest(unittest.TestCase):
    def test_tracks_level2_core_imports(self):
        # Every builder imports its real dependencies at level 2 (from ..core.hexgrid import HexGrid);
        # those files must count as staleness inputs, or an edit to pipeline/core/ never rebuilds
        # anything and `build` keeps reporting "up to date" over stale web/data output.
        helpers = m.helper_files(ROOT / "pipeline" / "build" / "cities.py")
        names = {p.relative_to(ROOT).as_posix() for p in helpers}
        self.assertIn("pipeline/core/hexgrid.py", names)
        self.assertIn("pipeline/core/geo.py", names)
        self.assertIn("pipeline/core/store.py", names)
        # sibling helpers are still tracked (the level-1 case that always worked)
        self.assertIn("pipeline/build/growth.py", names)
        self.assertIn("pipeline/build/yields.py", names)

    def test_every_builder_sees_the_core_it_imports(self):
        for name, mod in BUILDERS.items():
            helpers = m.helper_files(Path(mod.__file__))
            self.assertIn(Path(mod.__file__), helpers)
            # world/cities/... all import ..core.hk or ..core.geo etc.; none may be invisible
            core_hits = {p.name for p in helpers if p.parent.name == "core"}
            self.assertTrue(core_hits, f"builder {name} tracks no pipeline/core module")


if __name__ == "__main__":
    unittest.main()