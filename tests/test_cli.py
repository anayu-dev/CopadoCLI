import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from copado_hx.cli import main


class CliTests(unittest.TestCase):
    def test_init_creates_config_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / ".copado-hx.json"

            code = main(
                [
                    "--config",
                    str(config_path),
                    "init",
                    "--name",
                    "Demo",
                    "--default-org",
                    "dev",
                    "--copado-username",
                    "dev@example.com",
                    "--story",
                    "US-001",
                ]
            )

            self.assertEqual(code, 0)
            data = json.loads(config_path.read_text(encoding="utf-8"))
            self.assertEqual(data["project"]["name"], "Demo")
            self.assertEqual(data["salesforce"]["default_org"], "dev")
            self.assertEqual(data["copado"]["story"], "US-001")

    def test_retrieve_dry_run_uses_config_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / ".copado-hx.json"
            main(["--config", str(config_path), "init", "--default-org", "dev", "--force"])

            stdout = io.StringIO()
            with redirect_stdout(stdout):
                code = main(["--config", str(config_path), "--dry-run", "retrieve"])

            self.assertEqual(code, 0)
            self.assertIn("sf project retrieve start --target-org dev", stdout.getvalue())

    def test_pipeline_dry_run_runs_copado_action_with_story_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / ".copado-hx.json"
            main(
                [
                    "--config",
                    str(config_path),
                    "init",
                    "--default-org",
                    "dev",
                    "--integration-org",
                    "int",
                    "--force",
                ]
            )

            stdout = io.StringIO()
            with redirect_stdout(stdout):
                code = main(
                    [
                        "--config",
                        str(config_path),
                        "--dry-run",
                        "pipeline",
                        "run",
                        "--stage",
                        "validate",
                        "--stage",
                        "copado:story-commit",
                        "--story",
                        "US-100",
                    ]
                )

            self.assertEqual(code, 0)
            output = stdout.getvalue()
            self.assertIn("sf project deploy start --target-org int", output)
            self.assertIn("sf copado story commit --story US-100", output)


if __name__ == "__main__":
    unittest.main()
