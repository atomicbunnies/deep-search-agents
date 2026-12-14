import unittest

from deep_search_agents.config import AppConfig, ConfigurationError, RequestBudget, load_config


class ConfigurationTests(unittest.TestCase):
    def test_local_defaults_require_no_credentials(self) -> None:
        config = load_config({})

        self.assertEqual(config.app_env, "development")
        self.assertEqual(config.search_provider, "local")
        self.assertEqual(config.model_provider, "local")
        self.assertEqual(config.request_timeout_seconds, 10.0)
        self.assertEqual(config.model_timeout_seconds, 120.0)
        self.assertEqual(config.max_requests, 20)
        self.assertEqual(config.max_results_per_query, 10)
        self.assertEqual(config.max_response_bytes, 1_000_000)
        self.assertFalse(config.to_safe_dict()["search_api_key_configured"])

    def test_tavily_keyless_is_allowed_only_outside_production(self) -> None:
        config = load_config({"APP_ENV": "test", "SEARCH_PROVIDER": "tavily"})
        self.assertEqual(config.search_provider, "tavily")
        self.assertFalse(config.search_api_key)

        with self.assertRaises(ConfigurationError) as context:
            load_config(
                {
                    "APP_ENV": "production",
                    "SEARCH_PROVIDER": "tavily",
                    "MODEL_PROVIDER": "gemini",
                    "MODEL_API_KEY": "model-key",
                }
            )
        self.assertEqual(context.exception.field_name, "SEARCH_API_KEY")

    def test_environment_values_are_loaded_and_validated(self) -> None:
        config = load_config(
            {
                "APP_ENV": "test",
                "SEARCH_PROVIDER": "search-service",
                "MODEL_PROVIDER": "model-service",
                "MODEL_NAME": "research-model",
                "SEARCH_API_KEY": "search-secret",
                "MODEL_API_KEY": "model-secret",
                "REQUEST_TIMEOUT_SECONDS": "12.5",
                "MODEL_TIMEOUT_SECONDS": "120",
                "MAX_REQUESTS": "30",
                "MAX_RESULTS_PER_QUERY": "8",
                "MAX_RESPONSE_BYTES": "2048",
                "STORAGE_PATH": "runs",
            }
        )

        self.assertEqual(config.model_name, "research-model")
        self.assertEqual(config.request_timeout_seconds, 12.5)
        self.assertEqual(config.model_timeout_seconds, 120.0)
        self.assertEqual(config.max_requests, 30)
        self.assertEqual(config.max_results_per_query, 8)
        self.assertEqual(config.max_response_bytes, 2048)
        self.assertEqual(config.storage_path, "runs")
        self.assertTrue(config.to_safe_dict()["search_api_key_configured"])
        self.assertTrue(config.to_safe_dict()["model_api_key_configured"])

    def test_gemini_key_alias_configures_model_without_exposing_secret(self) -> None:
        config = load_config(
            {
                "MODEL_PROVIDER": "gemini",
                "MODEL_NAME": "gemini-test",
                "GEMINI_API_KEY": "gemini-secret",
            }
        )

        self.assertTrue(config.to_safe_dict()["model_api_key_configured"])
        self.assertNotIn("gemini-secret", repr(config.to_safe_dict()))

    def test_invalid_values_raise_actionable_errors(self) -> None:
        invalid_cases = (
            ({"MAX_REQUESTS": "many"}, "MAX_REQUESTS"),
            ({"REQUEST_TIMEOUT_SECONDS": "0"}, "REQUEST_TIMEOUT_SECONDS"),
            ({"REQUEST_TIMEOUT_SECONDS": "nan"}, "REQUEST_TIMEOUT_SECONDS"),
            ({"MODEL_TIMEOUT_SECONDS": "0"}, "MODEL_TIMEOUT_SECONDS"),
            ({"MAX_RESULTS_PER_QUERY": "-1"}, "MAX_RESULTS_PER_QUERY"),
            ({"APP_ENV": "staging"}, "APP_ENV"),
            ({"SEARCH_PROVIDER": "remote"}, "SEARCH_API_KEY"),
        )
        for environment, field_name in invalid_cases:
            with self.subTest(environment=environment):
                with self.assertRaises(ConfigurationError) as context:
                    load_config(environment)
                self.assertEqual(context.exception.field_name, field_name)
                self.assertIn(field_name, str(context.exception))

    def test_production_requires_non_local_providers_and_keys(self) -> None:
        with self.assertRaises(ConfigurationError) as context:
            load_config({"APP_ENV": "production"})
        self.assertEqual(context.exception.field_name, "SEARCH_PROVIDER")

        with self.assertRaises(ConfigurationError) as context:
            load_config({"APP_ENV": "production", "SEARCH_PROVIDER": "remote"})
        self.assertEqual(context.exception.field_name, "SEARCH_API_KEY")

    def test_secrets_are_redacted_from_repr_and_safe_output(self) -> None:
        secret = "super-secret-token"
        config = load_config(
            {
                "SEARCH_PROVIDER": "remote",
                "SEARCH_API_KEY": f"  {secret}  ",
            }
        )

        self.assertNotIn(secret, repr(config))
        safe_output = repr(config.to_safe_dict())
        self.assertNotIn(secret, safe_output)
        self.assertNotIn("SEARCH_API_KEY", config.to_safe_dict())
        self.assertTrue(config.to_safe_dict()["search_api_key_configured"])

    def test_blank_secret_is_not_treated_as_configured(self) -> None:
        with self.assertRaises(ConfigurationError) as context:
            load_config({"SEARCH_PROVIDER": "remote", "SEARCH_API_KEY": "   "})
        self.assertEqual(context.exception.field_name, "SEARCH_API_KEY")

    def test_configuration_errors_do_not_echo_secrets(self) -> None:
        secret = "do-not-print-this"
        with self.assertRaises(ConfigurationError) as context:
            load_config(
                {
                    "SEARCH_PROVIDER": "remote",
                    "SEARCH_API_KEY": secret,
                    "MAX_REQUESTS": "invalid",
                }
            )
        self.assertNotIn(secret, str(context.exception))
        self.assertNotIn(secret, repr(context.exception.as_dict()))

    def test_request_budget_enforces_request_limit_and_timeout(self) -> None:
        now = [100.0]
        budget = RequestBudget(2, 10.0, clock=lambda: now[0])

        self.assertEqual(budget.begin_request(), 10.0)
        now[0] = 102.0
        self.assertEqual(budget.begin_request(), 8.0)
        self.assertEqual(budget.requests_used, 2)

        with self.assertRaises(ConfigurationError) as context:
            budget.begin_request()
        self.assertEqual(context.exception.field_name, "MAX_REQUESTS")

        timed_out = RequestBudget(2, 10.0, clock=lambda: now[0])
        now[0] = 200.0
        with self.assertRaises(ConfigurationError) as context:
            timed_out.begin_request()
        self.assertEqual(context.exception.field_name, "REQUEST_TIMEOUT_SECONDS")


class AppConfigConstructionTests(unittest.TestCase):
    def test_direct_construction_uses_the_same_validation(self) -> None:
        with self.assertRaises(ConfigurationError):
            AppConfig(max_requests=0)

        with self.assertRaises(ConfigurationError):
            AppConfig(request_timeout_seconds="10")

        with self.assertRaises(ConfigurationError):
            AppConfig(model_timeout_seconds=0)

        config = AppConfig(max_requests=2, request_timeout_seconds=5.0)
        self.assertIsInstance(config.new_request_budget(), RequestBudget)


if __name__ == "__main__":
    unittest.main()
