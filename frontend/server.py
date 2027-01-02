from __future__ import annotations

import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
API_KEY_FILE = ROOT / "api_key.txt"
STYLE_FILE = ROOT / "output" / "style" / "profile.json"
EXTRACTOR_CLI = ROOT / "lean_extractor" / "src" / "cli.py"
MAX_BODY_BYTES = 2 * 1024 * 1024
VALID_MODES = {"concise", "standard", "annotated"}
DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_STYLE: dict[str, Any] = {
    "exposition_order": "match_lean",
    "layout": "flowing_paragraphs",
    "lemma_signposting": "explicit",
    "base_case_style": "explicit_label",
    "phrasing": {
        "introduce_variable": "Let",
        "introduce_assumption": "Assume",
        "introduce_goal": "It suffices to show",
        "induction": "We proceed by induction on",
        "cases": "We consider cases on",
        "contradiction": "This gives a contradiction",
        "reflexivity": "This holds by reflexivity",
        "simplification": "Simplifying yields",
        "intermediate_claim": "We claim that",
    },
    "custom_notes": [],
}
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def load_api_key() -> str:
    env_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if env_key:
        return env_key.removeprefix("Bearer ").strip()

    try:
        lines = API_KEY_FILE.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise ApiError(
            503,
            "api_key_missing",
            "Set OPENAI_API_KEY or provide the local api_key.txt file.",
        ) from exc

    for line in lines:
        value = line.strip()
        if not value or value.startswith("#"):
            continue
        if "=" in value:
            name, candidate = value.split("=", 1)
            if name.strip().upper() in {"API_KEY", "OPENAI_API_KEY"}:
                value = candidate.strip().strip("\"'")
        return value.removeprefix("Bearer ").strip()
    raise ApiError(503, "api_key_missing", "The local API key file is empty.")


def parse_chat_json(value: str) -> dict[str, Any]:
    text = value.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE)
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ApiError(502, "invalid_model_response", "The model returned invalid JSON.") from exc
    if not isinstance(parsed, dict):
        raise ApiError(502, "invalid_model_response", "The model response must be a JSON object.")
    return parsed


def chat_completion_json(messages: list[dict[str, str]]) -> dict[str, Any]:
    key = load_api_key()
    base_url = os.environ.get("OPENAI_BASE_URL", DEFAULT_OPENAI_BASE_URL).rstrip("/")
    model = os.environ.get("OPENAI_MODEL", DEFAULT_OPENAI_MODEL)
    url = f"{base_url}/chat/completions"
    body = json.dumps(
        {
            "model": model,
            "messages": messages,
            "temperature": 0,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ApiError(
            502,
            "upstream_api_error",
            f"The configured model endpoint returned HTTP {exc.code}.",
        ) from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise ApiError(502, "upstream_unavailable", "The configured model endpoint is unavailable.") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ApiError(502, "invalid_upstream_response", "The model endpoint returned invalid JSON.") from exc

    try:
        content = result["choices"][0]["message"]["content"]
        if isinstance(content, list):
            content = "".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )
        if not isinstance(content, str):
            raise TypeError("message content is not text")
    except (KeyError, IndexError, TypeError) as exc:
        raise ApiError(502, "invalid_model_response", "The model response has no message content.") from exc
    return parse_chat_json(content)


def validate_style_profile(profile: Any) -> dict[str, Any]:
    if not isinstance(profile, dict):
        raise ApiError(400, "invalid_style", "The style profile must be a JSON object.")
    merged = {**DEFAULT_STYLE, **profile}
    allowed = {
        "exposition_order": {"match_lean", "forward", "backward"},
        "layout": {"flowing_paragraphs", "numbered_steps", "structured_bullets"},
        "lemma_signposting": {"explicit", "minimal"},
        "base_case_style": {"explicit_label", "inline"},
    }
    for field, choices in allowed.items():
        if merged.get(field) not in choices:
            raise ApiError(400, "invalid_style", f"Invalid value for {field}.")
    if not isinstance(merged.get("phrasing"), dict) or not all(
        isinstance(key, str) and isinstance(value, str)
        for key, value in merged["phrasing"].items()
    ):
        raise ApiError(400, "invalid_style", "The phrasing profile must contain text values.")
    notes = merged.get("custom_notes", [])
    if isinstance(notes, str):
        notes = [notes] if notes.strip() else []
    if not isinstance(notes, list) or not all(isinstance(note, str) for note in notes):
        raise ApiError(400, "invalid_style", "custom_notes must be a list of strings.")
    merged["custom_notes"] = notes
    return merged


def read_style_profile() -> dict[str, Any]:
    try:
        profile = json.loads(STYLE_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return validate_style_profile(DEFAULT_STYLE)
    except (OSError, json.JSONDecodeError) as exc:
        raise ApiError(500, "style_read_failed", "The saved style profile could not be read.") from exc
    return validate_style_profile(profile)


def write_style_profile(profile: Any) -> dict[str, Any]:
    validated = validate_style_profile(profile)
    try:
        STYLE_FILE.parent.mkdir(parents=True, exist_ok=True)
        temporary = STYLE_FILE.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(validated, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temporary.replace(STYLE_FILE)
    except OSError as exc:
        raise ApiError(500, "style_write_failed", "The style profile could not be saved.") from exc
    return validated


def validate_project_dir(project_dir: Any) -> str | None:
    if project_dir is None:
        return None
    if not isinstance(project_dir, str) or not project_dir.strip():
        raise ApiError(400, "invalid_project_dir", "project_dir must be a non-empty directory path.")
    project = Path(project_dir).expanduser().resolve()
    if not project.is_dir():
        raise ApiError(400, "invalid_project_dir", "project_dir must be an existing directory.")
    return str(project)


def find_lean_command(project_dir: str | None) -> tuple[list[str], Path | None]:
    project_dir = validate_project_dir(project_dir)
    if project_dir is not None:
        project = Path(project_dir)
        lake = os.environ.get("LAKE_EXE") or shutil.which("lake")
        if not lake:
            raise ApiError(503, "lean_unavailable", "Lake is required to validate this project.")
        return [lake, "env", "lean"], project

    lean = os.environ.get("LEAN_EXE") or shutil.which("lean")
    if not lean:
        raise ApiError(
            503,
            "lean_unavailable",
            "Lean is not installed or is not on PATH; validation was not performed.",
        )
    return [lean], None


def compile_lean_source(source: str, project_dir: str | None = None) -> dict[str, Any]:
    command, working_dir = find_lean_command(project_dir)
    temp_dir = working_dir or ROOT
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            suffix=".lean",
            prefix=".lean-assistant-",
            dir=temp_dir,
            delete=False,
        ) as source_file:
            source_file.write(source)
            temp_path = Path(source_file.name)
        completed = subprocess.run(
            [*command, str(temp_path)],
            cwd=working_dir or ROOT,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ApiError(504, "lean_timeout", "Lean validation exceeded the 120 second limit.") from exc
    except OSError as exc:
        raise ApiError(503, "lean_unavailable", "Lean could not be started for validation.") from exc
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)

    combined = "\n".join(part for part in (completed.stdout, completed.stderr) if part).strip()
    safe_output = combined.replace(str(temp_path), "input.lean")[:12000] if temp_path else combined[:12000]
    diagnostics: list[dict[str, Any]] = []
    diagnostic_pattern = re.compile(r"^(?:.*?\.lean:)?(\d+):(\d+):\s*(error|warning):\s*(.*)$")
    for line in combined.splitlines():
        match = diagnostic_pattern.match(line.strip())
        if match:
            diagnostics.append(
                {
                    "line": int(match.group(1)),
                    "col": int(match.group(2)),
                    "severity": match.group(3),
                    "message": match.group(4),
                }
            )
    return {
        "passed": completed.returncode == 0,
        "diagnostics": diagnostics,
        "output": safe_output,
    }


def normalize_lean_code(value: Any) -> str:
    if not isinstance(value, str):
        raise ApiError(502, "invalid_model_response", "The response did not include Lean source text.")
    text = value.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:lean)?\s*|\s*```$", "", text, flags=re.IGNORECASE)
    return text.strip()


def contains_unapproved_placeholder(source: str) -> bool:
    return bool(re.search(r"\b(?:sorry|admit|axiom)\b", source))


def formalize_statement(
    statement: str,
    clarifications: Any,
    project_dir: str | None,
) -> dict[str, Any]:
    if not isinstance(statement, str) or not statement.strip():
        raise ApiError(400, "empty_statement", "Enter a theorem statement.")
    if len(statement) > 50000:
        raise ApiError(413, "statement_too_large", "The theorem statement is too large.")
    project_dir = validate_project_dir(project_dir)
    if clarifications is None:
        clarifications = {}
    if not isinstance(clarifications, dict):
        raise ApiError(400, "invalid_clarifications", "clarifications must be a JSON object.")

    system_prompt = (
        "You are a cautious Lean 4 autoformalizer. Return JSON only with keys "
        "status ('ready' or 'needs_clarification'), gaps (array of objects with "
        "category, question, and optional choices), assumptions (array of assumptions "
        "you would need to add), and lean_source (string). Never guess a type, domain, "
        "quantifier, definition, or hypothesis. If any are missing or ambiguous, set "
        "status to needs_clarification, explain every gap, and leave lean_source empty. "
        "Do not use sorry, admit, or axioms. Generate Lean 4 source only when all "
        "semantic details are explicit. The backend will compile-check the result."
    )
    user_prompt = json.dumps(
        {"statement": statement, "clarifications": clarifications},
        ensure_ascii=False,
    )
    parsed = chat_completion_json(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
    )
    gaps = parsed.get("gaps", [])
    assumptions = parsed.get("assumptions", [])
    if not isinstance(gaps, list) or not isinstance(assumptions, list):
        raise ApiError(502, "invalid_model_response", "The model returned malformed clarification data.")
    if parsed.get("status") != "ready" or gaps or assumptions:
        if not gaps and not assumptions:
            raise ApiError(
                502,
                "invalid_model_response",
                "The model requested clarification without specifying any gaps.",
            )
        return {
            "status": "needs_clarification",
            "verified": False,
            "gaps": gaps,
            "assumptions": assumptions,
            "lean_source": "",
            "validation": {"passed": False, "diagnostics": []},
        }

    lean_source = normalize_lean_code(parsed.get("lean_source"))
    if not lean_source:
        raise ApiError(502, "invalid_model_response", "The model returned an empty Lean source.")
    if contains_unapproved_placeholder(lean_source):
        return {
            "status": "validation_failed",
            "verified": False,
            "lean_source": lean_source,
            "gaps": [],
            "assumptions": [],
            "validation": {
                "passed": False,
                "diagnostics": [
                    {
                        "severity": "error",
                        "message": "Generated source contains sorry, admit, or an axiom.",
                    }
                ],
            },
        }

    try:
        validation = compile_lean_source(lean_source, project_dir)
    except ApiError as exc:
        if exc.code != "lean_unavailable":
            raise
        return {
            "status": "validation_unavailable",
            "verified": False,
            "lean_source": lean_source,
            "gaps": [],
            "assumptions": [],
            "validation": {"passed": False, "diagnostics": [], "message": exc.message},
        }

    if not validation["passed"]:
        return {
            "status": "validation_failed",
            "verified": False,
            "lean_source": lean_source,
            "gaps": [],
            "assumptions": [],
            "validation": validation,
        }
    return {
        "status": "verified",
        "verified": True,
        "lean_source": lean_source,
        "gaps": [],
        "assumptions": [],
        "validation": validation,
    }


def run_extractor(source: str, mode: Any, project_dir: Any) -> dict[str, Any]:
    if not isinstance(mode, str) or mode not in VALID_MODES:
        raise ApiError(400, "invalid_mode", "mode must be concise, standard, or annotated.")
    if not isinstance(source, str) or not source.strip():
        raise ApiError(400, "empty_source", "Enter Lean source before translating.")
    if len(source) > 500000:
        raise ApiError(413, "source_too_large", "The Lean source is too large.")
    project_dir = validate_project_dir(project_dir)
    if not EXTRACTOR_CLI.is_file():
        raise ApiError(
            503,
            "extractor_unavailable",
            "lean_extractor/src/cli.py is missing. The InfoTree extractor and fidelity validator are required for Lean → Human translation.",
        )

    api_key = load_api_key()
    base_url = os.environ.get("OPENAI_BASE_URL", DEFAULT_OPENAI_BASE_URL).rstrip("/")
    model = os.environ.get("OPENAI_MODEL", DEFAULT_OPENAI_MODEL)
    output_root = ROOT / "output"
    try:
        with tempfile.TemporaryDirectory(prefix="lean-assistant-", dir=ROOT) as work_dir:
            work_path = Path(work_dir)
            source_path = work_path / "input.lean"
            source_path.write_text(source, encoding="utf-8")
            result_root = work_path / "result"
            style_path = result_root / "style" / "profile.json"
            style_path.parent.mkdir(parents=True, exist_ok=True)
            style_path.write_text(
                json.dumps(read_style_profile(), ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            command = [
                sys.executable,
                str(EXTRACTOR_CLI),
                str(source_path),
                "--mode",
                mode,
                "--backend",
                "openai",
                "--out-root",
                str(result_root),
            ]
            if project_dir:
                command.extend(["--project-dir", str(Path(project_dir).expanduser().resolve())])
            environment = os.environ.copy()
            environment.update(
                {
                    "OPENAI_API_KEY": api_key,
                    "OPENAI_BASE_URL": base_url,
                    "OPENAI_MODEL": model,
                }
            )
            completed = subprocess.run(
                command,
                cwd=ROOT,
                env=environment,
                capture_output=True,
                text=True,
                timeout=240,
                check=False,
            )
            if completed.returncode != 0:
                detail = (completed.stderr or completed.stdout).strip()[:4000]
                detail = detail.replace(api_key, "[redacted API key]")
                raise ApiError(
                    422,
                    "translation_failed",
                    detail or "The Lean extractor could not complete the translation.",
                )
            stem = source_path.stem
            refined_path = result_root / "refined" / f"{stem}.{mode}.json"
            ir_path = result_root / "ir" / f"{stem}.ir.json"
            validation_path = result_root / "validation" / f"{stem}.validation.json"
            try:
                refined = json.loads(refined_path.read_text(encoding="utf-8"))
                ir = json.loads(ir_path.read_text(encoding="utf-8"))
                validation = json.loads(validation_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise ApiError(
                    502,
                    "invalid_extractor_output",
                    "The extractor did not produce the required IR, refined output, and validation JSON.",
                ) from exc
    except subprocess.TimeoutExpired as exc:
        raise ApiError(504, "translation_timeout", "Lean extraction exceeded the 240 second limit.") from exc
    except OSError as exc:
        raise ApiError(503, "extractor_unavailable", "The Lean extractor could not be started.") from exc

    if not isinstance(refined, dict) or not isinstance(ir, dict) or not isinstance(validation, dict):
        raise ApiError(502, "invalid_extractor_output", "The extractor output must contain JSON objects.")
    refined_validation = refined.get("validation")
    return {
        **refined,
        "ir": ir,
        "validation": validation if isinstance(validation, dict) else refined_validation,
    }


def decode_request_body(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    if handler.headers.get_content_type() != "application/json":
        raise ApiError(415, "content_type_required", "Send a JSON request body.")
    try:
        length = int(handler.headers.get("Content-Length", "0"))
    except ValueError as exc:
        raise ApiError(400, "invalid_content_length", "Invalid Content-Length.") from exc
    if length <= 0:
        raise ApiError(400, "empty_request", "The JSON request body is empty.")
    if length > MAX_BODY_BYTES:
        raise ApiError(413, "request_too_large", "The request body exceeds the size limit.")
    try:
        payload = json.loads(handler.rfile.read(length).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ApiError(400, "invalid_json", "The request body is not valid JSON.") from exc
    if not isinstance(payload, dict):
        raise ApiError(400, "invalid_json", "The request body must be a JSON object.")
    return payload


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "LeanAssistant/1.0"

    def log_message(self, format_string: str, *args: Any) -> None:
        path = urllib.parse.urlsplit(self.path).path
        print(f"{self.client_address[0]} {self.command} {path}")

    def _send_bytes(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, "application/json; charset=utf-8", body)

    def _send_error(self, error: ApiError) -> None:
        self._send_json(
            error.status,
            {"error": {"code": error.code, "message": error.message}},
        )

    def _check_local_origin(self) -> None:
        if not self.client_address[0].startswith(("127.", "::1")):
            raise ApiError(403, "local_only", "This service accepts requests from localhost only.")
        origin = self.headers.get("Origin")
        if not origin:
            return
        parsed = urllib.parse.urlsplit(origin)
        if parsed.scheme not in {"http", "https"} or parsed.hostname not in {"127.0.0.1", "localhost"}:
            raise ApiError(403, "invalid_origin", "Requests must originate from the local workbench.")

    def do_GET(self) -> None:
        path = urllib.parse.urlsplit(self.path).path
        try:
            if path == "/api/health":
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "extractor_available": EXTRACTOR_CLI.is_file(),
                        "lean_available": bool(
                            os.environ.get("LEAN_EXE") or shutil.which("lean")
                        ),
                        "lake_available": bool(
                            os.environ.get("LAKE_EXE") or shutil.which("lake")
                        ),
                        "api_key_configured": bool(
                            os.environ.get("OPENAI_API_KEY") or API_KEY_FILE.is_file()
                        ),
                    },
                )
                return
            if path == "/api/style":
                self._send_json(200, {"profile": read_style_profile()})
                return
            static_file = STATIC_FILES.get(path)
            if static_file:
                file_name, content_type = static_file
                content = (ROOT / file_name).read_bytes()
                self._send_bytes(200, content_type, content)
                return
            raise ApiError(404, "not_found", "The requested resource was not found.")
        except ApiError as exc:
            self._send_error(exc)
        except OSError:
            self._send_error(ApiError(500, "file_read_failed", "The requested local file could not be read."))

    def do_POST(self) -> None:
        try:
            self._check_local_origin()
            payload = decode_request_body(self)
            path = urllib.parse.urlsplit(self.path).path
            if path == "/api/translate":
                result = run_extractor(
                    payload.get("source", ""),
                    payload.get("mode", "standard"),
                    payload.get("project_dir"),
                )
                self._send_json(200, result)
                return
            if path == "/api/refine":
                result = run_extractor(
                    payload.get("source", ""),
                    payload.get("mode", "standard"),
                    payload.get("project_dir"),
                )
                self._send_json(200, result)
                return
            if path == "/api/formalize":
                result = formalize_statement(
                    payload.get("statement", ""),
                    payload.get("clarifications"),
                    payload.get("project_dir"),
                )
                self._send_json(200, result)
                return
            if path == "/api/validate":
                source = payload.get("source", "")
                if not isinstance(source, str) or not source.strip():
                    raise ApiError(400, "empty_source", "Enter Lean source before validating.")
                self._send_json(
                    200,
                    {"validation": compile_lean_source(source, payload.get("project_dir"))},
                )
                return
            raise ApiError(404, "not_found", "The requested resource was not found.")
        except ApiError as exc:
            self._send_error(exc)

    def do_PUT(self) -> None:
        try:
            self._check_local_origin()
            payload = decode_request_body(self)
            if urllib.parse.urlsplit(self.path).path != "/api/style":
                raise ApiError(404, "not_found", "The requested resource was not found.")
            profile = payload.get("profile", payload)
            self._send_json(200, {"profile": write_style_profile(profile)})
        except ApiError as exc:
            self._send_error(exc)


def main() -> None:
    host = os.environ.get("LEAN_ASSISTANT_HOST", "127.0.0.1")
    try:
        port = int(os.environ.get("LEAN_ASSISTANT_PORT", "8765"))
    except ValueError as exc:
        raise SystemExit("LEAN_ASSISTANT_PORT must be an integer.") from exc
    server = ThreadingHTTPServer((host, port), RequestHandler)
    print(f"Lean Assistant backend listening on http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
