"""Check what the sample PDF saver leaves on disk. The restart trial is replaced."""

import contextlib
import errno
import io
import os
import stat
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from pdf_export import try_report

OUTPUT = "march-sample.pdf"
PDF = b"%PDF-1.7\r\n\x00\xff synthetic\n%%EOF\n"
OTHER = b"someone else's bytes\n"


class TryReportTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.chdir(self.enterContext(TemporaryDirectory())))
        trial = mock.patch.object(try_report, "trial", return_value=PDF)
        self.trial = self.enterContext(trial)

    def run_main(self, *args):
        argv = mock.patch.object(sys, "argv", ["try_report", *args])
        with argv, contextlib.redirect_stdout(io.StringIO()):
            return try_report.main()

    def assert_short_error(self, *args):
        error = self.run_main(*args)
        self.assertIsInstance(error, str)
        self.assertTrue(error.strip())
        self.assertEqual(len(error.splitlines()), 1)
        self.assertLess(len(error), 200)

    def assert_only_output(self, content):
        self.assertEqual(os.listdir(), [OUTPUT])
        self.assertEqual(Path(OUTPUT).read_bytes(), content)

    def assert_only_dangling_link(self):
        self.assertEqual(os.listdir(), [OUTPUT])
        self.assertEqual(os.readlink(OUTPUT), "missing")

    def test_saves_exact_bytes_in_private_file(self):
        self.addCleanup(os.umask, os.umask(0o022))
        self.assertIsNone(self.run_main())
        self.assert_only_output(PDF)
        mode = os.lstat(OUTPUT).st_mode
        self.assertTrue(stat.S_ISREG(mode))
        self.assertEqual(stat.S_IMODE(mode), 0o600)

    def test_repeat_keeps_original(self):
        self.assertIsNone(self.run_main())
        self.trial.return_value = OTHER
        self.assert_short_error()
        self.assert_only_output(PDF)

    def test_arguments_are_rejected_before_trial(self):
        self.assert_short_error("other.pdf")
        self.trial.assert_not_called()
        self.assertEqual(os.listdir(), [])

    def test_existing_file_is_kept(self):
        Path(OUTPUT).write_bytes(OTHER)
        self.assert_short_error()
        self.trial.assert_not_called()
        self.assert_only_output(OTHER)

    def test_dangling_symlink_is_kept(self):
        os.symlink("missing", OUTPUT)
        self.assert_short_error()
        self.trial.assert_not_called()
        self.assert_only_dangling_link()

    def test_file_created_during_trial_is_kept(self):
        def trial():
            Path(OUTPUT).write_bytes(OTHER)
            return PDF

        self.trial.side_effect = trial
        self.assert_short_error()
        self.assert_only_output(OTHER)

    def test_dangling_symlink_created_during_trial_is_kept(self):
        self.trial.side_effect = lambda: os.symlink("missing", OUTPUT) or PDF
        self.assert_short_error()
        self.assert_only_dangling_link()

    def test_failed_trial_saves_nothing(self):
        for failure in (AssertionError, ImportError, KeyboardInterrupt, OSError):
            with self.subTest(failure=failure.__name__):
                self.trial.side_effect = failure("synthetic")
                self.assert_short_error()
                self.assertEqual(os.listdir(), [])

    def test_failed_fsync_leaves_nothing(self):
        seen = []

        def fail(fd):
            seen.append((os.path.lexists(OUTPUT), os.fstat(fd).st_size))
            raise OSError(errno.EIO, "synthetic")

        with mock.patch.object(os, "fsync", side_effect=fail):
            self.assert_short_error()
        # All bytes were flushed before the sync, and the final name was unused.
        self.assertEqual(seen, [(False, len(PDF))])
        self.assertEqual(os.listdir(), [])

    def test_failed_link_leaves_nothing(self):
        failure = OSError(errno.EPERM, "synthetic")
        with mock.patch.object(os, "link", side_effect=failure) as link:
            self.assert_short_error()
        link.assert_called_once()
        self.assertEqual(os.listdir(), [])
