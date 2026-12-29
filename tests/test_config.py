from pathlib import Path
import tempfile
import unittest

from hea.core.config import ConfigurationError, load_config


class ConfigTests(unittest.TestCase):
    def test_load_project_config(self):
        config = load_config(Path(__file__).parents[1] / "config" / "hea.toml")
        self.assertEqual(config.host.name, "HEA")
        self.assertEqual(config.event_bus.queue_capacity, 128)
        self.assertTrue(config.security.audit_required)
        self.assertEqual(config.security.audit_log_path, "logs/security-audit.jsonl")

    def test_reject_zero_queue_capacity(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.toml"
            path.write_text("[event_bus]\nqueue_capacity = 0\n", encoding="utf-8")
            with self.assertRaises(ConfigurationError):
                load_config(path)

    def test_reject_invalid_log_level(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.toml"
            path.write_text('[logging]\nlevel = "TRACE"\n', encoding="utf-8")
            with self.assertRaises(ConfigurationError):
                load_config(path)

    def test_local_llm_settings_are_loaded(self):
        config = load_config(Path(__file__).parents[1] / "config" / "hea.toml")
        self.assertEqual(config.llm.base_url, "http://127.0.0.1:9931")
        self.assertEqual(config.llm.model, "local-model")
        self.assertTrue(config.kpsp.enabled)
        self.assertEqual(config.kpsp.heartbeat_interval_seconds, 2.0)
        self.assertEqual(config.kpsp.heartbeat_timeout_seconds, 15.0)

    def test_reject_invalid_kpsp_heartbeat_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad-kpsp.toml"
            path.write_text(
                "[kpsp]\nheartbeat_interval_seconds = 5.0\n"
                "heartbeat_timeout_seconds = 8.0\n",
                encoding="utf-8",
            )
            with self.assertRaises(ConfigurationError):
                load_config(path)

    def test_remote_llm_endpoint_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "remote.toml"
            path.write_text('[llm]\nbase_url = "http://example.com:9931"\n', encoding="utf-8")
            with self.assertRaises(ConfigurationError):
                load_config(path)


if __name__ == "__main__":
    unittest.main()
