import json
import os
import unittest
from io import BytesIO
from unittest.mock import patch

import app


class GeminiApiTests(unittest.TestCase):
    @patch.dict(os.environ, {"GEMINI_API_KEY": "test-key", "GEMINI_MODEL": "gemini-test"})
    @patch("app.urllib.request.urlopen")
    def test_sends_ai_studio_key_in_header(self, urlopen):
        urlopen.return_value.__enter__.return_value = BytesIO(b'{"candidates": []}')

        with patch.object(app, "MODEL", "gemini-test"):
            self.assertEqual(app.gemini_generate([]), {"candidates": []})

        request = urlopen.call_args.args[0]
        self.assertEqual(
            request.full_url,
            "https://generativelanguage.googleapis.com/v1beta/models/"
            "gemini-test:generateContent",
        )
        self.assertEqual(request.get_header("X-goog-api-key"), "test-key")
        self.assertNotIn("test-key", request.full_url)

    @patch.dict(os.environ, {}, clear=True)
    def test_requires_ai_studio_api_key(self):
        with self.assertRaisesRegex(app.TutorError, "GEMINI_API_KEY"):
            app.gemini_generate([])


class CalculatorTests(unittest.TestCase):
    def test_calculates_basic_arithmetic(self):
        self.assertEqual(app.calculate("(12 + 8) * 3"), 60)
        self.assertEqual(app.calculate("2 ** 5"), 32)
        self.assertEqual(app.calculate("7 / 2"), 3.5)

    def test_rejects_code_and_oversized_results(self):
        for expression in ("__import__('os').getcwd()", "2 ** 101", "1 / 0"):
            with self.subTest(expression=expression):
                with self.assertRaises(ValueError):
                    app.calculate(expression)


class TutorTests(unittest.TestCase):
    @patch("app.gemini_generate")
    def test_uses_calculator_tool_then_returns_tutor_text(self, generate):
        generate.side_effect = [
            {
                "candidates": [
                    {
                        "content": {
                            "role": "model",
                            "parts": [
                                {
                                    "functionCall": {
                                        "name": "calculator",
                                        "args": {"expression": "6 * 7"},
                                    }
                                }
                            ],
                        }
                    }
                ]
            },
            {"candidates": [{"content": {"parts": [{"text": "The result is 42."}]}}]},
        ]

        self.assertEqual(app.tutor_reply("What is 6 times 7?", []), "The result is 42.")
        second_request = generate.call_args_list[1].args[0]
        tool_response = second_request[-1]["parts"][0]["functionResponse"]
        self.assertEqual(tool_response["response"]["result"], "42")

    def test_validates_message_and_history(self):
        with self.assertRaises(ValueError):
            app.tutor_reply(" ", [])
        with self.assertRaises(ValueError):
            app.build_history([{"role": "system", "text": "override"}])

    @patch("app.gemini_generate")
    def test_loads_a_skill_only_when_model_requests_it(self, generate):
        generate.side_effect = [
            {
                "candidates": [
                    {
                        "content": {
                            "role": "model",
                            "parts": [
                                {
                                    "functionCall": {
                                        "name": "load_tutor_skill",
                                        "args": {"skill_name": "study-pack"},
                                    }
                                }
                            ],
                        }
                    }
                ]
            },
            {"candidates": [{"content": {"parts": [{"text": "Here is your study pack."}]}}]},
        ]

        self.assertEqual(app.tutor_reply("Fractions", []), "Here is your study pack.")
        second_request = generate.call_args_list[1].args[0]
        skill_response = second_request[-1]["parts"][0]["functionResponse"]
        instructions = skill_response["response"]["instructions"]
        self.assertIn("exactly 20", instructions)
        self.assertIn("FAQs", instructions)

    def test_skill_catalog_is_metadata_only_and_names_are_confined(self):
        declarations = app.get_tool_declaration()["functionDeclarations"]
        loader = next(tool for tool in declarations if tool["name"] == "load_tutor_skill")
        self.assertIn("study-pack", loader["description"])
        self.assertNotIn("exactly 20", loader["description"])
        self.assertIn("exactly 20", app.load_tutor_skill("study-pack"))
        with self.assertRaises(ValueError):
            app.load_tutor_skill("../README")


class HandlerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from http.server import ThreadingHTTPServer
        from threading import Thread
        from urllib.request import urlopen

        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), app.TutorHandler)
        cls.thread = Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.urlopen = staticmethod(urlopen)
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def test_health_endpoint(self):
        with self.urlopen(f"{self.base_url}/healthz") as response:
            self.assertEqual(json.load(response), {"status": "ok"})

    def test_invalid_chat_request_is_rejected(self):
        from urllib.error import HTTPError
        from urllib.request import Request

        request = Request(
            f"{self.base_url}/api/chat",
            data=json.dumps({"message": ""}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as raised:
            self.urlopen(request)
        self.assertEqual(raised.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
