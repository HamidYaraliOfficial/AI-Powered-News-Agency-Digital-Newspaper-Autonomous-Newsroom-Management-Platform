#!/usr/bin/env python3
"""Standard-library tests for the roadmap progress calculator."""

import unittest

from update_progress import calculate_progress, render_progress, update_readme


class ProgressTests(unittest.TestCase):
    def test_counts_only_after_the_actual_phase_heading(self):
        roadmap = (
            "## Delivery rules\\n"
            "- Update the README after the checklist in `## Phases`.\\n"
            "## Status legend\\n"
            "- [x] This legend item is not delivery work.\\n"
            "- [ ] This legend item is not delivery work either.\\n"
            "## Phases\\n"
            "- [x] Done\\n"
            "- [ ] Open\\n"
            "- [X] Also done\\n"
        )
        self.assertEqual(calculate_progress(roadmap), (2, 3, 67))

    def test_heading_must_be_a_real_markdown_heading(self):
        with self.assertRaises(ValueError):
            calculate_progress("# Roadmap\\nMention ## Phases inline only\\n- [x] Not a phase")

    def test_empty_ledger_is_rejected(self):
        with self.assertRaises(ValueError):
            calculate_progress("# Roadmap\\n## Phases\\nNo tasks yet")

    def test_banner_is_inserted_at_the_beginning_and_replaced(self):
        block = render_progress(1, 4, 25)
        initial = update_readme("# Project\\n", block)
        self.assertTrue(initial.startswith("<!-- PROJECT-PROGRESS:START -->"))
        refreshed = update_readme(initial, render_progress(2, 4, 50))
        self.assertEqual(refreshed.count("PROJECT-PROGRESS:START"), 1)
        self.assertIn("50%", refreshed)
        self.assertNotIn("25%", refreshed)


if __name__ == "__main__":
    unittest.main()
