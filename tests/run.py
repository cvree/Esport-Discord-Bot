import unittest

from src.model import ROOT, save_json
from src import site


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern="test_*.py")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failed = len(result.failures) + len(result.errors)
    save_json(ROOT / "preview/test-results.json",
              {"passed": result.testsRun - failed - len(result.skipped), "failed": failed,
               "skipped": len(result.skipped), "automated": "Local unit and simulated Discord integration",
               "live": "See PROJECT_STATUS.md"})
    site.main()
    raise SystemExit(0 if result.wasSuccessful() else 1)
