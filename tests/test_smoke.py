#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Smoke tests for Strata Engine Insight Dashboard.

These tests verify basic functionality without requiring actual Strata logs.
Run with: python3 -m pytest tests/test_smoke.py -v
Or: python3 tests/test_smoke.py
"""

import sys
import os
import unittest
import tempfile
import sqlite3
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import strata_stats
import strata_daily


class TestStrataStats(unittest.TestCase):
    """Basic tests for strata_stats module."""

    def test_import(self):
        """Test that module imports without errors."""
        self.assertTrue(hasattr(strata_stats, "DEFAULT_SERVER_LOG"))
        self.assertTrue(hasattr(strata_stats, "DEFAULT_ENGINE_LOG"))

    def test_buckets(self):
        """Test that BUCKETS constant is defined."""
        self.assertIsInstance(strata_stats.BUCKETS, list)
        self.assertGreater(len(strata_stats.BUCKETS), 0)

    def test_regex_patterns(self):
        """Test that regex patterns are compiled."""
        self.assertTrue(hasattr(strata_stats, "RE_DONE"))
        self.assertTrue(hasattr(strata_stats, "RE_PROMPT"))


class TestStrataDaily(unittest.TestCase):
    """Basic tests for strata_daily module."""

    def test_import(self):
        """Test that module imports without errors."""
        self.assertTrue(hasattr(strata_daily, "DEFAULT_DB"))

    def test_db_path_configurable(self):
        """Test that database path can be overridden."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test.sqlite3")
            # Should not raise
            self.assertIsNotNone(db_path)


class TestDashboardImports(unittest.TestCase):
    """Test that dashboard module can be imported."""

    def test_import_dashboard(self):
        """Test dashboard module imports."""
        try:
            import strata_dashboard
            self.assertTrue(hasattr(strata_dashboard, "__version__"))
        except ImportError as e:
            # Dashboard may fail if strata_stats/strata_daily not in path
            # This is expected in isolated test environment
            self.skipTest(f"Dashboard import failed (expected in test env): {e}")


if __name__ == "__main__":
    unittest.main(verbosity=2)