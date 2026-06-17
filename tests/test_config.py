import unittest

from copado_hx.config import ConfigError, default_config, parse_config_value, render_template, set_path
from copado_hx.lifecycle import copado_action_args, slugify


class ConfigTests(unittest.TestCase):
    def test_render_template_omits_empty_placeholder_items(self):
        rendered = render_template(
            ["sf", "copado", "story", "commit", "--story", "{story}", "--target", "{target_env}"],
            {"story": "US-001", "target_env": ""},
        )

        self.assertEqual(rendered, ["sf", "copado", "story", "commit", "--story", "US-001"])

    def test_copado_action_renders_default_template(self):
        config = default_config()
        set_path(config, "copado.story", "US-001")

        self.assertEqual(
            copado_action_args(config, "story-commit"),
            ["sf", "copado", "story", "commit", "--story", "US-001"],
        )

    def test_unknown_copado_action_reports_available_actions(self):
        with self.assertRaises(ConfigError) as ctx:
            copado_action_args(default_config(), "missing")

        self.assertIn("story-commit", str(ctx.exception))

    def test_parse_config_value_keeps_bare_strings(self):
        self.assertEqual(parse_config_value("dev-org"), "dev-org")
        self.assertEqual(parse_config_value('["a", "b"]'), ["a", "b"])
        self.assertEqual(parse_config_value("true"), True)

    def test_slugify_story_key(self):
        self.assertEqual(slugify(" US 123 / Checkout Flow "), "us-123-checkout-flow")


if __name__ == "__main__":
    unittest.main()
