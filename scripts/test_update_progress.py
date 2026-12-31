#!/usr/bin/env python3
"""Standard-library tests for the roadmap progress calculator."""

import unittest

from update_progress import calculate_progress, render_progress, update_readme


class ProgressTests(unittest.TestCase):
    def test_ignores_status_legend_before_phases(self):
        roadmap = (
            "## Status legend\n- [x] This legend is not a delivery item\n"
            "## Phases\n- [x] Done\n- [ ] Open\n- [X] Also done\n"
        )
        self.assertEqual(calculate_progress(roadmap), (2, 3, 67))

    def test_empty_ledger_is_rejected(self):
        with self.assertRaises(ValueError):
            calculate_progress("# Roadmap\n## Phases\nNo tasks yet")

    def test_banner_is_inserted_at_the_beginning_and_replaced(self):
        block = render_progress(1, 4, 25)
        initial = update_readme("# Project\n", block)
        self.assertTrue(initial.startswith("<!-- PROJECT-PROGRESS:START -->"))
        refreshed = update_readme(initial, render_progress(2, 4, 50))
        self.assertEqual(refreshed.count("PROJECT-PROGRESS:START"), 1)
        self.assertIn("50%", refreshed)
        self.assertNotIn("25%", refreshed)


if __name__ == "__main__":
    unittest.main()
