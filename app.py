import ast
import json
import math
import operator
import os
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


HOST = "0.0.0.0"
PORT = int(os.environ.get("PORT", "8080"))
MAX_REQUEST_BYTES = 16_384
MAX_HISTORY_ITEMS = 12
MAX_TEXT_LENGTH = 2_000
MAX_CALCULATION_MAGNITUDE = 1e100
LOCATION = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
MODEL = os.environ.get("VERTEX_MODEL", "gemini-2.5-flash")
SYSTEM_INSTRUCTION = (
    "You are a patient tutor. Adapt explanations to the learner's level, "
    "teach one step at a time, ask guiding questions instead of immediately "
    "giving away answers, and check understanding. Use the calculator tool "
    "when arithmetic helps. Never claim that you used a tool unless you did."
)

OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

TOOL_DECLARATION = {
    "functionDeclarations": [
        {
            "name": "calculator",
            "description": "Evaluate a basic arithmetic expression.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "expression": {
                        "type": "STRING",
                        "description": "Arithmetic using numbers and +, -, *, /, //, %, or **.",
                    }
                },
                "required": ["expression"],
            },
        }
    ]
}

INDEX_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Student Tutor Agent</title>
  <style>
    body { font: 16px system-ui, sans-serif; max-width: 760px; margin: 2rem auto; padding: 0 1rem; color: #1f2328; }
    h1 { margin-bottom: .25rem; }
    #messages { min-height: 18rem; border: 1px solid #d1d9e0; border-radius: 8px; padding: 1rem; margin: 1.25rem 0; }
    .message { white-space: pre-wrap; overflow-wrap: anywhere; margin: .75rem 0; }
    .user { color: #0969da; }
    form { display: flex; gap: .5rem; }
    input { flex: 1; min-width: 0; padding: .75rem; }
    button { padding: .75rem 1rem; cursor: pointer; }
    #status { color: #57606a; min-height: 1.5rem; }
  </style>
</head>
<body>
  <h1>Student Tutor Agent</h1>
  <p>Ask about a topic. The tutor will guide you step by step.</p>
  <div id="messages" aria-live="polite"></div>
  <form id="chat-form">
    <input id="message" maxlength="2000" placeholder="What would you like to learn?" required>
    <button id="send" type="submit">Send</button>
  </form>
  <p id="status" role="status"></p>
  <script>
    const form = document.querySelector("#chat-form");
    const input = document.querySelector("#message");
    const messages = document.querySelector("#messages");
    const status = document.querySelector("#status");
    const history = [];

    function addMessage(role, text) {
      const line = document.createElement("p");
      line.className = `message ${role}`;
      line.textContent = `${role === "user" ? "You" : "Tutor"}: ${text}`;
      messages.append(line);
    }

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const text = input.value.trim();
      if (!text) return;
      input.disabled = true;
      document.querySelector("#send").disabled = true;
      status.textContent = "Thinking...";
      addMessage("user", text);
      try {
        const response = await fetch("/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message: text, history })
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || "The tutor could not respond.");
        addMessage("model", result.reply);
        history.push({ role: "user", text }, { role: "model", text: result.reply });
        if (history.length > 12) history.splice(0, history.length - 12);
        input.value = "";
        status.textContent = "";
      } catch (error) {
        status.textContent = error.message;
      } finally {
        input.disabled = false;
        document.querySelector("#send").disabled = false;
        input.focus();
      }
    });
  </script>
</body>
</html>
"""


class TutorError(Exception):
    pass


def calculate(expression):
    if not isinstance(expression, str) or not expression or len(expression) > 200:
        raise ValueError("Enter a short arithmetic expression.")
    try:
        tree = ast.parse(expression, mode="eval")
    except (RecursionError, SyntaxError) as exc:
        raise ValueError("That is not a valid arithmetic expression.") from exc
    if sum(1 for _ in ast.walk(tree)) > 40:
        raise ValueError("The expression is too complex.")

    def evaluate(node):
        if isinstance(node, ast.Expression):
            return evaluate(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            if not math.isfinite(node.value) or abs(node.value) > MAX_CALCULATION_MAGNITUDE:
                raise ValueError("The number is outside the supported range.")
            return node.value
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = evaluate(node.operand)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
            left = evaluate(node.left)
            right = evaluate(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 100:
                raise ValueError("The exponent is too large.")
            result = OPERATORS[type(node.op)](left, right)
            if (
                type(result) not in (int, float)
                or not math.isfinite(result)
                or abs(result) > MAX_CALCULATION_MAGNITUDE
            ):
                raise ValueError("The result is outside the supported range.")
            return result
        raise ValueError("Only basic arithmetic is supported.")

    try:
        return evaluate(tree)
    except (ArithmeticError, OverflowError) as exc:
        raise ValueError("That arithmetic expression cannot be evaluated.") from exc


def get_access_token():
    metadata_url = (
        "http://metadata.google.internal/computeMetadata/v1/"
        "instance/service-accounts/default/token"
    )
    request = urllib.request.Request(
        metadata_url, headers={"Metadata-Flavor": "Google"}
    )
    try:
        with urllib.request.urlopen(request, timeout=2) as response:
            return json.load(response)["access_token"]
    except (urllib.error.URLError, TimeoutError, KeyError, json.JSONDecodeError):
        try:
            result = subprocess.run(
                ["gcloud", "auth", "application-default", "print-access-token"],
                check=True,
                capture_output=True,
                text=True,
                timeout=10,
            )
        except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise TutorError(
                "No Google Cloud credentials found. On your computer, run "
                "'gcloud auth application-default login'."
            ) from exc
        token = result.stdout.strip()
        if not token:
            raise TutorError("Google Cloud returned an empty access token.")
        return token


def vertex_generate(contents):
    project = os.environ.get("GOOGLE_CLOUD_PROJECT")
    if not project:
        raise TutorError("Set the GOOGLE_CLOUD_PROJECT environment variable.")
    project_path = urllib.parse.quote(project, safe="")
    location_path = urllib.parse.quote(LOCATION, safe="")
    model_path = urllib.parse.quote(MODEL, safe="-.")
    url = (
        "https://aiplatform.googleapis.com/v1/projects/"
        f"{project_path}/locations/{location_path}/publishers/google/models/"
        f"{model_path}:generateContent"
    )
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM_INSTRUCTION}]},
        "contents": contents,
        "tools": [TOOL_DECLARATION],
        "generationConfig": {"temperature": 0.4, "maxOutputTokens": 1024},
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {get_access_token()}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        print(f"Vertex AI request failed with HTTP {exc.code}.")
        raise TutorError(
            "Vertex AI could not answer. Check that the API is enabled, "
            "the model is available in this location, and the runtime service "
            "account has the Vertex AI User role."
        ) from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"Vertex AI request failed: {exc}")
        raise TutorError("Could not connect to Vertex AI. Try again shortly.") from exc


def build_history(history):
    if not isinstance(history, list):
        raise ValueError("Conversation history must be a list.")
    result = []
    for item in history[-MAX_HISTORY_ITEMS:]:
        if not isinstance(item, dict):
            raise ValueError("Conversation history contains an invalid item.")
        role = item.get("role")
        text = item.get("text")
        if role not in ("user", "model") or not isinstance(text, str):
            raise ValueError("Conversation history contains an invalid message.")
        if len(text) > MAX_TEXT_LENGTH:
            raise ValueError("A conversation message is too long.")
        result.append({"role": role, "parts": [{"text": text}]})
    return result


def tutor_reply(message, history):
    if not isinstance(message, str) or not message.strip():
        raise ValueError("Enter a question for the tutor.")
    if len(message) > MAX_TEXT_LENGTH:
        raise ValueError("Your question must be 2,000 characters or fewer.")
    contents = build_history(history)
    contents.append({"role": "user", "parts": [{"text": message.strip()}]})

    for _ in range(3):
        response = vertex_generate(contents)
        candidates = response.get("candidates", [])
        if not candidates:
            raise TutorError("Vertex AI returned no answer. Please try again.")
        candidate_content = candidates[0].get("content", {})
        parts = candidate_content.get("parts", [])
        calls = [part["functionCall"] for part in parts if "functionCall" in part]
        if not calls:
            reply = "\n".join(part["text"] for part in parts if "text" in part).strip()
            if not reply:
                raise TutorError("Vertex AI returned an empty answer. Please try again.")
            return reply

        contents.append(candidate_content)
        function_responses = []
        for call in calls:
            name = call.get("name")
            args = call.get("args", {})
            if name != "calculator" or not isinstance(args, dict):
                result = {"error": "This tool call is not supported."}
            else:
                try:
                    result = {"result": str(calculate(args.get("expression")))}
                except ValueError as exc:
                    result = {"error": str(exc)}
            function_responses.append(
                {"functionResponse": {"name": name, "response": result}}
            )
        contents.append({"role": "user", "parts": function_responses})

    raise TutorError("The tutor used too many tools in one turn. Please try again.")


class TutorHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            body = INDEX_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/healthz":
            self.send_json(200, {"status": "ok"})
            return
        self.send_json(404, {"error": "Not found."})

    def do_POST(self):
        if self.path != "/api/chat":
            self.send_json(404, {"error": "Not found."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_REQUEST_BYTES:
                self.send_json(413, {"error": "Request body is missing or too large."})
                return
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                raise ValueError("Request body must be a JSON object.")
            reply = tutor_reply(payload.get("message"), payload.get("history", []))
        except (ValueError, json.JSONDecodeError) as exc:
            self.send_json(400, {"error": str(exc)})
            return
        except TutorError as exc:
            self.send_json(502, {"error": str(exc)})
            return
        self.send_json(200, {"reply": reply})

    def send_json(self, status, value):
        body = json.dumps(value).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format_string, *args):
        print("%s - %s" % (self.address_string(), format_string % args))


if __name__ == "__main__":
    ThreadingHTTPServer((HOST, PORT), TutorHandler).serve_forever()
