from __future__ import annotations

import argparse
import subprocess
import tempfile
import unittest
import os
from pathlib import Path
from unittest.mock import patch

from hive_ipp_bridge import cli, ipp_command


def completed(returncode: int = 0, stdout: str = "", stderr: str = ""):
    return subprocess.CompletedProcess([], returncode, stdout, stderr)


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.patcher = patch.object(cli.Path, "home", return_value=Path(self.tmp_dir.name))
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        self.tmp_dir.cleanup()

    @patch.dict(os.environ, {}, clear=True)
    @patch.object(cli, "secret_store", return_value=True)
    @patch.object(cli.enrollment, "claim")
    @patch("builtins.input", return_value="pasted-link")
    def test_enrollment_prompts_and_stores_claimed_credentials(
        self, prompt_input, claim, store
    ):
        claim.return_value = cli.enrollment.Credentials("jwt", "client", "org")

        self.assertTrue(cli.enroll_credentials())

        prompt_input.assert_called_once()
        claim.assert_called_once_with("pasted-link")
        self.assertEqual(
            store.call_args_list,
            [unittest.mock.call("client-id", "client"),
             unittest.mock.call("org-id", "org"),
             unittest.mock.call("jwt", "jwt"),
             unittest.mock.call("endpoint", "https://cloudnode.pmitc.papercut.com/print")],
        )

    @patch.dict(os.environ, {}, clear=True)
    @patch.object(cli, "secret_clear")
    @patch.object(cli, "secret_store", side_effect=(True, False))
    @patch.object(cli.enrollment, "claim")
    @patch("builtins.input", return_value="pasted-link")
    def test_enrollment_rolls_back_partial_keyring_write(
        self, _input, claim, _store, clear
    ):
        claim.return_value = cli.enrollment.Credentials("jwt", "client", "org")

        self.assertFalse(cli.enroll_credentials())

        clear.assert_called_once_with("client-id")

    @patch.object(cli, "secret_store", return_value=True)
    @patch.object(cli, "secret_lookup", return_value=None)
    @patch("builtins.input", return_value="https://eu.hive.papercut.com/setup?t=test")
    def test_existing_installation_can_add_regional_endpoint(self, _input, _lookup, store):
        self.assertTrue(cli.ensure_endpoint())
        store.assert_called_once_with("endpoint", "https://cloudnode.eu.pmitc.papercut.com/print")

    @patch.object(cli, "secret_lookup", return_value="https://example.com/print")
    def test_rejects_untrusted_stored_endpoint(self, _lookup):
        self.assertFalse(cli.ensure_endpoint())

    @patch.object(ipp_command, "secret")
    @patch.object(ipp_command.subprocess, "run", return_value=completed())
    def test_adapter_uses_regional_endpoint(self, run, secret):
        secret.side_effect = lambda key: {
            "jwt": "jwt", "client-id": "client", "org-id": "org",
            "endpoint": "https://cloudnode.eu.pmitc.papercut.com/print",
        }[key]
        with tempfile.NamedTemporaryFile(suffix=".pdf") as document, \
             patch.object(ipp_command.sys, "argv", ["adapter", document.name]):
            self.assertEqual(ipp_command.main(), 0)
        command = run.call_args.args[0]
        self.assertEqual(command[command.index("--endpoint") + 1],
                         "https://cloudnode.eu.pmitc.papercut.com/print")

    @patch.object(ipp_command, "secret")
    @patch.object(ipp_command.subprocess, "run")
    def test_adapter_refuses_untrusted_endpoint(self, run, secret):
        secret.side_effect = lambda key: "https://example.com/print" if key == "endpoint" else "value"
        with tempfile.NamedTemporaryFile(suffix=".pdf") as document, \
             patch.object(ipp_command.sys, "argv", ["adapter", document.name]):
            self.assertEqual(ipp_command.main(), 1)
        run.assert_not_called()

    @patch.dict(os.environ, {
        "IPP_MEDIA_COL": "{media-size={x-dimension=21000 y-dimension=29700} media-source=main}",
        "IPP_MEDIA_DEFAULT": "na_letter_8.5x11in",
    }, clear=True)
    def test_adapter_uses_explicit_media_collection_before_default(self):
        self.assertEqual(ipp_command.media_dimensions(), (210000, 297000))

    @patch.dict(os.environ, {"IPP_MEDIA": "iso_a4_210x297mm"}, clear=True)
    def test_adapter_accepts_named_media(self):
        self.assertEqual(ipp_command.media_dimensions(), (210000, 297000))

    @patch.dict(os.environ, {"IPP_MEDIA": "unsupported-size"}, clear=True)
    def test_adapter_rejects_unknown_media(self):
        with self.assertRaisesRegex(ValueError, "unsupported or invalid"):
            ipp_command.media_dimensions()

    @patch.dict(os.environ, {"IPP_MEDIA_COL": "{media-size={x-dimension=0 y-dimension=29700}}"}, clear=True)
    def test_adapter_rejects_invalid_media_dimensions(self):
        with self.assertRaisesRegex(ValueError, "unsupported or invalid"):
            ipp_command.media_dimensions()

    def test_parser_exposes_document_for_test_command(self):
        args = cli.parser().parse_args(["test", "document.pdf"])
        self.assertEqual(args.document, Path("document.pdf"))
        self.assertIs(args.handler, cli.test_command)

    @patch.object(cli, "run")
    def test_queue_uri_extracts_device_uri(self, run):
        run.return_value = completed(stdout=f"device for {cli.QUEUE_NAME}: {cli.DEVICE_URI}\n")
        self.assertEqual(cli.queue_uri(), cli.DEVICE_URI)
    @patch.object(cli, "run")
    def test_queue_uri_accepts_an_empty_printer_list(self, run):
        run.return_value = completed(returncode=1, stderr="lpstat: No destinations added.\n")
        self.assertIsNone(cli.queue_uri())


    def test_service_quotes_adapter_path(self):
        unit = cli.service_text("/usr/sbin/ippeveprinter")
        self.assertIn('ExecStart="/usr/sbin/ippeveprinter"', unit)
        self.assertIn('-c "', unit)
        self.assertIn('" "Hive IPP Bridge"', unit)

    def test_service_escapes_systemd_specifiers_in_executable_path(self):
        self.assertIn('ExecStart="/path/100%%/ippeveprinter"', cli.service_text("/path/100%/ippeveprinter"))

    @patch.object(cli.shutil, "which", return_value="/usr/bin/tool")
    @patch.object(cli, "queue_uri", return_value="ipp://example.test/other")
    def test_setup_refuses_conflicting_queue_before_keyring_write(self, _queue_uri, _which):
        with patch.object(cli, "secret_store") as store:
            self.assertEqual(cli.setup_command(unittest.mock.Mock()), 1)
            store.assert_not_called()


    @patch.object(cli, "require_commands", return_value=True)
    @patch.object(cli, "queue_uri", side_effect=(None, cli.DEVICE_URI))
    @patch.object(cli, "run", return_value=completed())
    def test_uninstall_removes_legacy_queue(self, run, _queue_uri, _requirements):
        self.assertEqual(cli.uninstall_command(argparse.Namespace(purge=False, full=False)), 0)
        self.assertIn(unittest.mock.call(["lpadmin", "-x", "PaperCut_Hive"]), run.call_args_list)

    @patch.object(cli, "require_commands", return_value=True)
    @patch.object(cli, "queue_uri", side_effect=cli.CupsError("scheduler unavailable"))
    def test_uninstall_reports_cups_failure(self, _queue_uri, _requirements):
        self.assertEqual(cli.uninstall_command(argparse.Namespace(purge=False, full=False)), 1)


    @patch.object(cli.socket, "create_connection")
    def test_wait_for_printer_succeeds_when_port_opens(self, create_connection):
        self.assertTrue(cli.wait_for_printer("ipp://localhost:8631/ipp/print", timeout=0.1))
        create_connection.assert_called_once_with(("localhost", 8631), timeout=0.2)

    @patch.object(cli.time, "sleep")
    @patch.object(cli.socket, "create_connection", side_effect=OSError("connection refused"))
    def test_wait_for_printer_times_out(self, create_connection, _sleep):
        self.assertFalse(cli.wait_for_printer("ipp://localhost:8631/ipp/print", timeout=0.01))
        self.assertTrue(create_connection.called)

    @patch.object(cli, "require_commands", return_value=True)
    @patch.object(cli.shutil, "which", return_value="/usr/sbin/ippeveprinter")
    @patch.object(cli, "queue_uri", return_value=None)
    @patch.object(cli, "wait_for_printer", return_value=False)
    @patch.object(cli, "run", return_value=completed())
    def test_setup_aborts_before_enrollment_if_printer_fails_to_start(self, _run, _wait, _queue_uri, _which, _req):
        with patch.object(cli, "enroll_credentials") as enroll:
            self.assertEqual(cli.setup_command(unittest.mock.Mock()), 1)
            enroll.assert_not_called()

    @patch.object(cli, "require_commands", return_value=True)
    @patch.object(cli.shutil, "which", return_value="/usr/sbin/ippeveprinter")
    @patch.object(cli, "queue_uri", return_value=None)
    @patch.object(cli, "wait_for_printer", return_value=True)
    @patch.object(cli, "secret_lookup", return_value=None)
    @patch.object(cli, "enroll_credentials", return_value=True)
    @patch.object(cli, "ensure_endpoint", return_value=True)
    @patch.object(cli, "run", return_value=completed())
    def test_setup_starts_service_and_queue_before_enrolling(self, run, _endpoint, enroll, _lookup, _wait, _queue, _which, _req):
        self.assertEqual(cli.setup_command(unittest.mock.Mock()), 0)
        run_cmds = [call.args[0] for call in run.call_args_list]
        lpadmin_calls = [cmd for cmd in run_cmds if cmd and cmd[0] == "lpadmin"]
        self.assertTrue(len(lpadmin_calls) > 0)
        self.assertIn(["systemctl", "--user", "restart", cli.SERVICE_NAME], run_cmds)
        enroll.assert_called_once()

    def test_full_remove_deletes_only_managed_install(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            install_dir = root / "lib"
            launcher = root / "hive-ipp-bridge"
            install_dir.mkdir()
            (install_dir / "cli.py").write_text("installed")
            launcher.write_text("HIVE_IPP_BRIDGE_LAUNCHER=1\n")
            with patch.object(cli, "INSTALL_DIR", install_dir), patch.object(cli, "LAUNCHER", launcher):
                self.assertTrue(cli.remove_user_program())
            self.assertFalse(install_dir.exists())
            self.assertFalse(launcher.exists())


if __name__ == "__main__":
    unittest.main()
