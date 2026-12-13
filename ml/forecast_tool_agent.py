"""Local Ollama (Qwen3) function-calling loop for autonomous forecasting experiments."""

from __future__ import annotations

import http.client
import json
import random
import re
import socket
import sys
import threading
import time
import urllib.parse
import uuid
from typing import Any, Callable

from ml.forecast_agent import (
    OLLAMA_MAX_LOOP_SECONDS,
    OLLAMA_NUM_CTX,
    OLLAMA_NUM_GPU,
    OLLAMA_REQUEST_TIMEOUT_SECONDS,
    OLLAMA_THINK,
    OLLAMA_URL,
    describe_generated_code_contract,
    ensure_agent_available,
)


MAX_TOOL_CALLS = 14
MAX_NON_TOOL_RESPONSES = 2
MAX_AGENT_LOOP_SECONDS = OLLAMA_MAX_LOOP_SECONDS
OLLAMA_PROGRESS_INTERVAL_SECONDS = 15
OLLAMA_RETRY_STATUS_CODES = {429, 503}
_TOOL_CALL_TAG = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.DOTALL)
_THINK_TAG = re.compile(r"<think>.*?</think>", re.DOTALL)

TOOLS = [
    {
        "type": "function",
        "name": "inspect_prepared_data",
        "description": (
            "Inspect the already-loaded prepared dataset schema, time-series "
            "profile, validation protocol, and existing generated candidates."
        ),
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "type": "function",
        "name": "evaluate_baseline_models",
        "description": (
            "Run configured benchmark models on the shared rolling validation "
            "windows only. Final-test observations are not used or returned."
        ),
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "type": "function",
        "name": "evaluate_incumbent_model",
        "description": (
            "Measure the active incumbent on the same rolling-validation "
            "windows before recommending a challenger promotion."
        ),
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "type": "function",
        "name": "run_experiment",
        "description": (
            "Write and execute a new Python forecasting algorithm on every shared "
            "rolling-validation window. The code must define "
            "forecast(series, horizon, seasonal_period). Returns actual metrics "
            "or execution errors. " + describe_generated_code_contract()
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Short descriptive name for the method, e.g. seasonal_ratio_trend.",
                },
                "code": {
                    "type": "string",
                    "description": "Complete Python source that follows the sandbox rules above.",
                },
            },
            "required": ["name", "code"],
        },
    },
    {
        "type": "function",
        "name": "evaluate_existing_candidate",
        "description": (
            "Re-evaluate an existing generated forecaster listed by "
            "inspect_prepared_data on the same validation windows."
        ),
        "parameters": {
            "type": "object",
            "properties": {"candidate_id": {"type": "string"}},
            "required": ["candidate_id"],
        },
    },
    {
        "type": "function",
        "name": "finish",
        "description": (
            "Finish after inspecting real experiment results. Select a successfully "
            "evaluated experiment or built-in model, choose a deployment action, "
            "and explain the evidence. System safeguards enforce promotion gates."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "experiment_id": {"type": "string"},
                "deployment_action": {
                    "type": "string",
                    "enum": [
                        "deploy_initial",
                        "retrain_incumbent",
                        "promote_challenger",
                        "retain_incumbent",
                        "no_deployment",
                    ],
                },
                "rationale": {"type": "string"},
            },
            "required": ["experiment_id", "deployment_action", "rationale"],
        },
    },
]


def _value(item: Any, name: str, default: Any = None) -> Any:
    if isinstance(item, dict):
        return item.get(name, default)
    return getattr(item, name, default)


def _report_progress(
    message: str,
    progress_callback: Callable[[str], None] | None,
) -> None:
    print(f"[forecasting] {message}", flush=True)
    if progress_callback is not None:
        progress_callback(message)


def _describe_tool_call(name: str, arguments: dict[str, Any]) -> str:
    descriptions = {
        "inspect_prepared_data": "inspect the selected group's data and validation setup",
        "evaluate_baseline_models": "evaluate benchmark models on the shared validation windows",
        "evaluate_incumbent_model": "compare the active model on those same validation windows",
        "run_experiment": (
            f"run generated experiment '{arguments.get('name', 'unnamed')}' "
            "against the shared validation windows"
        ),
        "evaluate_existing_candidate": (
            f"re-evaluate existing candidate '{arguments.get('candidate_id', 'unknown')}'"
        ),
        "finish": (
            "make a deployment recommendation using the measured results"
            if "deployment_action" in arguments
            else "submit the final report"
        ),
    }
    return descriptions.get(name, f"run tool '{name}'")


def _describe_tool_result(name: str, result: dict[str, Any]) -> str:
    if "error" in result:
        return f"Tool '{name}' returned an error: {result['error']}"

    if name == "inspect_prepared_data":
        profile = result.get("data_profile", {})
        validation = result.get("validation", {})
        if profile:
            filters = result.get("filters", {})
            group = ", ".join(
                f"{column}={value}" for column, value in filters.items()
            ) or "all groups"
            return (
                f"Inspected {profile.get('observations', 'unknown')} observations "
                f"for {result.get('target_column', 'the selected target')} "
                f"({group}), covering {profile.get('start', 'unknown')} to "
                f"{profile.get('end', 'unknown')}. "
                f"{validation.get('validation_windows', 0)} shared validation "
                "windows are available; the final test remains held out."
            )

    models = result.get("models")
    measurements: list[str] = []
    if isinstance(models, dict):
        for model_name, outcome in models.items():
            if not isinstance(outcome, dict):
                continue
            validation = outcome.get("validation", {})
            mae = validation.get("mae", {})
            mean = mae.get("mean")
            if outcome.get("status") == "evaluated" and mean is not None:
                std = mae.get("std")
                variation = f" +/- {std:,.2f}" if std is not None else ""
                detail = f"{model_name} MAE {mean:,.2f}{variation}"
                interval = validation.get("interval_coverage", {})
                coverage = interval.get("mean")
                if coverage is not None:
                    detail += (
                        f", interval coverage {coverage:.1%} "
                        f"({interval.get('observations', 0)} observations; "
                        f"mean width {interval.get('mean_width', 0):,.2f})"
                    )
                measurements.append(detail)
    if measurements:
        return "Measured rolling-validation results: " + "; ".join(measurements) + "."

    validation = result.get("validation", {})
    mae = validation.get("mae", {})
    if result.get("status") == "evaluated" and mae.get("mean") is not None:
        return (
            f"Measured incumbent rolling-validation MAE: {mae['mean']:,.2f} "
            f"+/- {mae.get('std', 0):,.2f}."
        )
    if name == "finish" and "deployment_action" in result:
        return (
            f"The agent recommends {result.get('deployment_action')} "
            f"for {result.get('model_name', 'the selected model')}: "
            f"{result.get('rationale', '')}"
        )
    if result.get("experiment_id"):
        return (
            f"Experiment {result['experiment_id']} completed for "
            f"{result.get('model_name', 'candidate')}."
        )
    return f"Tool '{name}' completed with actual results."


class OllamaRequestError(RuntimeError):
    """Ollama rejected a request or reported an error mid-stream."""

    def __init__(self, status: int | None, message: str) -> None:
        super().__init__(message)
        self.status = status


def _ollama_tools(declarations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert the flat tool declarations into Ollama's chat `tools` format."""

    return [
        {
            "type": "function",
            "function": {key: value for key, value in tool.items() if key != "type"},
        }
        for tool in declarations
    ]


def _parse_arguments(arguments: Any) -> Any:
    if arguments is None:
        return {}
    if isinstance(arguments, str):
        if not arguments.strip():
            return {}
        try:
            return json.loads(arguments)
        except json.JSONDecodeError:
            return arguments
    return arguments


def _extract_tool_calls(
    content: str,
    native_calls: list[Any],
) -> tuple[list[dict[str, Any]], bool]:
    """Return native tool calls, or Qwen `<tool_call>` blocks Ollama left in the text.

    The boolean reports whether the text contained a tool-call block that could
    not be parsed, so the agent can be told to resend valid JSON.
    """

    calls: list[dict[str, Any]] = []
    for call in native_calls:
        function = _value(call, "function", {}) or {}
        calls.append(
            {
                "id": _value(call, "id"),
                "name": _value(function, "name"),
                "arguments": _parse_arguments(_value(function, "arguments")),
            }
        )
    if calls:
        return calls, False

    malformed = "<tool_call>" in content
    for match in _TOOL_CALL_TAG.finditer(content):
        try:
            payload = json.loads(match.group(1))
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            calls.append(
                {
                    "id": None,
                    "name": payload.get("name"),
                    "arguments": _parse_arguments(
                        payload.get("arguments", payload.get("parameters"))
                    ),
                }
            )
    return calls, malformed and not calls


def _stream_ollama_chat(
    payload: dict[str, Any],
    timeout_seconds: float,
    progress_callback: Callable[[str], None] | None,
) -> dict[str, Any]:
    """POST one streamed /api/chat request and collect its text and tool calls."""

    parsed = urllib.parse.urlsplit(OLLAMA_URL)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError(
            f"Invalid Ollama URL {OLLAMA_URL!r}; expected for example "
            "http://localhost:11434."
        )
    connection_type = (
        http.client.HTTPSConnection
        if parsed.scheme == "https"
        else http.client.HTTPConnection
    )
    connection = connection_type(
        parsed.hostname,
        parsed.port,
        timeout=timeout_seconds,
    )
    timed_out = threading.Event()

    def abort_request() -> None:
        # Enforce a total deadline, not only a per-read socket timeout.
        timed_out.set()
        if connection.sock is not None:
            try:
                connection.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    watchdog = threading.Timer(timeout_seconds, abort_request)
    watchdog.daemon = True
    content_parts: list[str] = []
    tool_calls: list[Any] = []
    final_chunk: dict[str, Any] = {}
    text_open = False
    buffered_line = ""

    def publish_text(text: str) -> None:
        nonlocal text_open, buffered_line
        if not text:
            return
        if not text_open:
            sys.stdout.write("\n[Ollama] ")
            text_open = True
        sys.stdout.write(text)
        sys.stdout.flush()
        pending = buffered_line + text
        buffered_line = ""
        for line in pending.splitlines(keepends=True):
            if line.endswith(("\n", "\r")):
                if progress_callback is not None and line.strip():
                    progress_callback(f"Agent: {line.strip()}")
            else:
                buffered_line += line

    watchdog.start()
    try:
        connection.request(
            "POST",
            parsed.path.rstrip("/") + "/api/chat",
            body=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        if response.status != 200:
            detail = response.read().decode("utf-8", "replace").strip()
            try:
                detail = json.loads(detail).get("error", detail)
            except (json.JSONDecodeError, AttributeError):
                pass
            raise OllamaRequestError(
                response.status,
                f"Ollama returned HTTP {response.status}: {detail}",
            )
        while True:
            raw_line = response.readline()
            if not raw_line:
                break
            if not raw_line.strip():
                continue
            try:
                chunk = json.loads(raw_line)
            except json.JSONDecodeError as error:
                raise RuntimeError(
                    "Ollama returned an invalid streamed response chunk."
                ) from error
            if chunk.get("error"):
                raise OllamaRequestError(
                    None,
                    f"Ollama streaming error: {chunk['error']}",
                )
            message = chunk.get("message") or {}
            text = message.get("content") or ""
            if text:
                content_parts.append(text)
                publish_text(text)
            tool_calls.extend(message.get("tool_calls") or [])
            if chunk.get("done"):
                final_chunk = chunk
                break
    except (OSError, http.client.HTTPException) as error:
        if timed_out.is_set():
            raise TimeoutError(
                f"Ollama request exceeded its {timeout_seconds:.0f}-second "
                "total time limit."
            ) from error
        raise
    finally:
        watchdog.cancel()
        connection.close()
        if buffered_line.strip() and progress_callback is not None:
            progress_callback(f"Agent: {buffered_line.strip()}")
        if text_open:
            sys.stdout.write("\n")
            sys.stdout.flush()

    if timed_out.is_set():
        raise TimeoutError(
            f"Ollama request exceeded its {timeout_seconds:.0f}-second total time limit."
        )
    if not final_chunk:
        raise RuntimeError("Ollama's streamed response ended before its final chunk.")
    return {
        "content": "".join(content_parts),
        "tool_calls": tool_calls,
        "done_reason": final_chunk.get("done_reason"),
    }


def run_ollama_tool_loop(
    *,
    user_request: str,
    model: str,
    tool_handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]],
    progress_callback: Callable[[str], None] | None = None,
    system_prompt: str | None = None,
    tools: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run local Ollama chat requests and execute its tool calls until it finishes.

    Defaults to the forecasting prompt and TOOLS; other agents (e.g. trend
    detection) pass their own ``system_prompt`` and ``tools`` with a ``finish`` tool.
    """

    ensure_agent_available(model)

    started_at = time.monotonic()
    deadline = started_at + MAX_AGENT_LOOP_SECONDS
    if system_prompt is not None:
        prompt = system_prompt
    else:
        prompt = f"""You are CitySignal's autonomous machine-learning forecasting engineer. You must perform the technical work yourself through the supplied tools. Do not claim data inspection, code execution, metrics, or experiment results that a tool did not return.

Manager request:
{user_request}

Inspect the prepared data first. Then determine which built-in baselines and new algorithms are worth evaluating. Generate the actual implementation code required for each experiment, execute it through the supplied tools, inspect the real rolling-validation results, debug failures using returned errors, and run revised or additional experiments when useful.

Use appropriate established machine-learning libraries available in the execution environment whenever they improve the solution. Do not assume a library is installed; use the available environment information and tool results. If the execution environment restricts imports or capabilities, work within those restrictions and explain the resulting limitations.

If an incumbent exists and you are considering a different implementation, compare the challenger and incumbent on the same rolling-validation windows, forecast horizons, and evaluation metrics before recommending a deployment action.

Choose when the available evidence is sufficient or the bounded experiment budget is exhausted.

Model comparison:
- After inspecting the data, call evaluate_baseline_models before choosing a
  model. The service runs naive, ETS, ARIMA, SARIMA, Prophet, and XGBoost on the
  same rolling-validation windows, plus the seasonal-naive benchmark.
- Compare prediction-interval coverage and mean interval width alongside MAE
  when the validation results provide them. Treat candidates within the configured
  interval_selection_metric_tolerance as accuracy-comparable; prefer coverage
  closer to the nominal level, with narrower intervals as a tie-breaker. Coverage
  is a small-sample estimate; do not claim calibration from only a few observations.
- Some models may be unavailable or ineligible for this dataset. Report those
  actual outcomes rather than claiming that every model completed successfully.
- Select the strongest eligible measured result, or run a generated challenger
  and choose it only if actual metrics and deployment safeguards support it.
- The service fits the chosen model and creates the requested forecast after
  selection. Do not claim a forecast or model artifact exists before it is
  actually produced.

Manager-facing output:
- Explain the outcome in plain language for a non-technical manager, not only
  with model names or metric values.
- In the final rationale, state which model was selected, what the historical
  and forecast values suggest about the main trend, and what the manager should
  review or consider next. Tie recommendations to observed data and results;
  do not invent operational causes or claim certainty.
- Clearly warn the manager if the final holdout sMAPE is at least 50%, if final
  holdout MAE is more than two rolling-validation standard deviations above its
  validation mean, or if data inspection indicates a possible level shift or
  limited seasonal history. Explain the concern and advise treating the forecast
  cautiously.
- The forecasting service saves a chart with historical values, predictions,
  and prediction intervals when the selected model supplies them, along with a
  manager summary. Do not claim intervals are available if the model returned
  none; identify when uncertainty bands are unavailable.
- Keep the final explanation concise, readable, and consistent with measured
  tool results. The service will also create deterministic trend and quality
  warnings from the actual series and evaluation metrics.

Rules:
- Before each tool call, provide a short, manager-facing visible progress update
  describing the next action and, when available, what measured results suggest.
  These are concise status summaries, not private chain-of-thought; never reveal
  hidden reasoning or internal deliberation.
- Choose only from candidates that a tool successfully evaluated.
- Use comparable chronological rolling-origin validation windows and prevent temporal data leakage.
- The final holdout must remain unseen throughout model development, candidate selection, and deployment decisions. Do not use its results to tune or select models.
- Generated Python must implement the required `forecast(series, horizon, seasonal_period)` interface when required by the execution tool's contract.
- Generate, evaluate, debug, and revise your own candidate implementations rather than relying exclusively on predefined baselines or candidates.
- Do not assume a candidate is superior without evidence from actual tool results.
- Call `finish` exactly once, after `inspect_prepared_data` succeeds, with an evaluated candidate ID and one permitted deployment action. Follow the tool's documented contract.
- Base your explanation and deployment recommendation on actual tool results. The system independently enforces validation, execution, and incumbent-promotion safeguards.
"""
    # Ollama is stateless, so the full conversation is resent on each request.
    # The instructions go in the system message, which Ollama keeps if it has
    # to truncate older turns to fit the context window.
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": prompt},
        {
            "role": "user",
            "content": "Begin the forecasting workflow now by calling the next required tool.",
        },
    ]
    tools = _ollama_tools(TOOLS if tools is None else tools)
    session_id = f"ollama-{uuid.uuid4().hex}"
    calls_used = 0
    requests_used = 0
    non_tool_responses = 0
    tool_trace: list[dict[str, Any]] = []
    _report_progress(
        f"Ollama agent {model} started at {OLLAMA_URL} "
        f"(maximum {MAX_AGENT_LOOP_SECONDS // 60} minutes).",
        progress_callback,
    )
    try:
        for _ in range(MAX_TOOL_CALLS):
            if deadline - time.monotonic() <= 0:
                raise TimeoutError(
                    f"Ollama forecasting exceeded its "
                    f"{MAX_AGENT_LOOP_SECONDS // 60}-minute time limit."
                )
            payload: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "tools": tools,
                "stream": True,
                "think": OLLAMA_THINK,
                "keep_alive": "30m",
                "options": {
                    "num_ctx": OLLAMA_NUM_CTX,
                    **({"num_gpu": OLLAMA_NUM_GPU} if OLLAMA_NUM_GPU is not None else {}),
                },
            }
            requests_used += 1
            request_number = requests_used
            timeout_seconds = min(
                OLLAMA_REQUEST_TIMEOUT_SECONDS,
                deadline - time.monotonic(),
            )
            request_started_at = time.monotonic()
            _report_progress(
                f"Ollama is starting response {request_number} "
                f"(up to {timeout_seconds:.0f}s; streamed updates enabled).",
                progress_callback,
            )
            estimated_tokens = len(json.dumps(messages)) // 3
            if estimated_tokens > OLLAMA_NUM_CTX * 0.9:
                _report_progress(
                    f"The conversation is roughly {estimated_tokens} tokens, close "
                    f"to the {OLLAMA_NUM_CTX}-token context window; Ollama may drop "
                    "older turns. Raise CITYSIGNAL_OLLAMA_NUM_CTX if needed.",
                    progress_callback,
                )
            stop_waiting = threading.Event()

            def report_waiting() -> None:
                while not stop_waiting.wait(OLLAMA_PROGRESS_INTERVAL_SECONDS):
                    elapsed = time.monotonic() - request_started_at
                    _report_progress(
                        f"Ollama is still working on response {request_number} "
                        f"({elapsed:.0f}s elapsed). The request is active; "
                        "no new visible update has arrived yet.",
                        progress_callback,
                    )

            waiting_thread = threading.Thread(
                target=report_waiting,
                name=f"ollama-progress-{request_number}",
                daemon=True,
            )
            waiting_thread.start()

            try:
                for attempt in range(4):
                    try:
                        reply = _stream_ollama_chat(
                            payload,
                            timeout_seconds,
                            progress_callback,
                        )
                        break

                    except OllamaRequestError as error:
                        if (
                            error.status not in OLLAMA_RETRY_STATUS_CODES
                            or attempt == 3
                        ):
                            raise

                        wait_seconds = min(30.0, 5.0 * (2 ** attempt)) + random.uniform(0, 1)
                        _report_progress(
                            f"Ollama is busy (HTTP {error.status}). Waiting "
                            f"{wait_seconds:.0f}s before retry {attempt + 1}/3.",
                            progress_callback,
                        )
                        time.sleep(wait_seconds)
                        timeout_seconds = min(
                            OLLAMA_REQUEST_TIMEOUT_SECONDS,
                            deadline - time.monotonic(),
                        )
                        if timeout_seconds <= 0:
                            raise TimeoutError(
                                "No time remains in the agent loop for a retry."
                            ) from error

            except TimeoutError as error:
                elapsed = time.monotonic() - request_started_at
                timeout_error = TimeoutError(
                    f"Ollama request {request_number} exceeded its "
                    f"{timeout_seconds:.0f}-second total time limit."
                )
                _report_progress(
                    f"Ollama request {request_number} failed after "
                    f"{elapsed:.1f}s ({type(timeout_error).__name__}: "
                    f"{timeout_error}).",
                    progress_callback,
                )
                raise timeout_error from error

            except OllamaRequestError as error:
                elapsed = time.monotonic() - request_started_at
                _report_progress(
                    f"Ollama request {request_number} was rejected "
                    f"after {elapsed:.1f}s ({type(error).__name__}: {error}).",
                    progress_callback,
                )
                raise RuntimeError(f"Ollama API request failed: {error}") from error

            except (ConnectionError, socket.gaierror) as error:
                elapsed = time.monotonic() - request_started_at
                _report_progress(
                    f"Ollama request {request_number} could not connect after "
                    f"{elapsed:.1f}s ({type(error).__name__}: {error}).",
                    progress_callback,
                )
                raise RuntimeError(
                    f"Could not reach Ollama at {OLLAMA_URL}: {error}. "
                    "Start Ollama (for example `ollama serve`) and retry."
                ) from error

            except Exception as error:
                elapsed = time.monotonic() - request_started_at
                _report_progress(
                    f"Ollama request {request_number} failed after "
                    f"{elapsed:.1f}s ({type(error).__name__}: {error}).",
                    progress_callback,
                )
                raise

            finally:
                stop_waiting.set()
                waiting_thread.join(timeout=1)

            _report_progress(
                f"Ollama responded to request {request_number} after "
                f"{time.monotonic() - request_started_at:.1f}s.",
                progress_callback,
            )
            if reply["done_reason"] == "length":
                _report_progress(
                    "Ollama stopped because the response reached the context "
                    "limit; the reply may be incomplete.",
                    progress_callback,
                )
            content = _THINK_TAG.sub("", reply["content"]).strip()
            function_calls, malformed_tool_text = _extract_tool_calls(
                content,
                reply["tool_calls"],
            )
            if reply["tool_calls"]:
                messages.append(
                    {
                        "role": "assistant",
                        "content": content,
                        "tool_calls": reply["tool_calls"],
                    }
                )
            elif function_calls:
                # Re-express text-embedded calls natively so the history stays consistent.
                messages.append(
                    {
                        "role": "assistant",
                        "content": _TOOL_CALL_TAG.sub("", content).strip(),
                        "tool_calls": [
                            {
                                "function": {
                                    "name": call["name"],
                                    "arguments": (
                                        call["arguments"]
                                        if isinstance(call["arguments"], dict)
                                        else {}
                                    ),
                                }
                            }
                            for call in function_calls
                        ],
                    }
                )
            else:
                messages.append({"role": "assistant", "content": content})

            if not function_calls:
                preview = " ".join(content.split())[:300]
                non_tool_responses += 1
                if non_tool_responses > MAX_NON_TOOL_RESPONSES:
                    raise RuntimeError(
                        f"Ollama model {model} repeatedly completed responses "
                        "without calling a forecasting tool "
                        f"({non_tool_responses} consecutive responses; "
                        f"done_reason={reply['done_reason']!r}; "
                        f"response={preview!r})."
                    )
                _report_progress(
                    "The agent returned a response without a tool call; requesting "
                    "the next required forecasting action.",
                    progress_callback,
                )
                nudge = (
                    "Your previous response did not call a forecasting tool. "
                    "Continue the requested forecasting workflow by immediately "
                    "calling the next required tool. If inspect_prepared_data has "
                    "not succeeded yet, call it first. Do not respond with another "
                    "status-only message. Do not select a model or make claims "
                    "without measured tool results."
                )
                if malformed_tool_text:
                    nudge = (
                        "Your previous tool call was not valid JSON. Call the tool "
                        "again with a JSON object for its arguments; escape newlines "
                        "and quotes inside string values such as code. "
                    ) + nudge
                messages.append({"role": "user", "content": nudge})
                continue

            non_tool_responses = 0
            for call in function_calls:
                calls_used += 1
                if calls_used > MAX_TOOL_CALLS:
                    raise RuntimeError(
                        f"Ollama model {model} exceeded the "
                        f"{MAX_TOOL_CALLS}-tool-call limit."
                    )
                name = call["name"]
                arguments = call["arguments"]
                if not isinstance(name, str):
                    raise ValueError("Ollama returned a malformed function call.")

                handler = tool_handlers.get(name)
                _report_progress(
                    "Agent requested: "
                    + _describe_tool_call(
                        name,
                        arguments if isinstance(arguments, dict) else {},
                    )
                    + ".",
                    progress_callback,
                )
                try:
                    # Small local models occasionally batch or garble calls;
                    # return those as tool errors so the agent can correct itself.
                    if not isinstance(arguments, dict):
                        raise ValueError(
                            "Tool arguments must be a JSON object matching the "
                            "tool's parameters."
                        )
                    if name == "finish" and len(function_calls) != 1:
                        raise ValueError(
                            "finish must be called on its own, after the other "
                            "tool results have been reviewed."
                        )
                    if handler is None:
                        raise ValueError(f"Unknown forecasting tool: {name!r}")
                    result = handler(arguments)
                except Exception as error:
                    result = {
                        "error": f"{type(error).__name__}: {error}",
                        "tool": name,
                    }
                if not isinstance(arguments, dict):
                    arguments = {}
                trace_result: dict[str, Any] = {"tool": name}
                if "error" in result:
                    trace_result["error"] = result["error"]
                else:
                    for key in ("experiment_id", "model_name", "deployment_action"):
                        if key in result:
                            trace_result[key] = result[key]
                _report_progress(
                    _describe_tool_result(name, result),
                    progress_callback,
                )
                tool_trace.append(
                    {
                        "name": name,
                        "arguments": {
                            key: value
                            for key, value in arguments.items()
                            if key != "code"
                        },
                        "result": trace_result,
                    }
                )
                tool_message: dict[str, Any] = {
                    "role": "tool",
                    "tool_name": name,
                    "content": json.dumps(result, allow_nan=False),
                }
                if call["id"]:
                    tool_message["tool_call_id"] = call["id"]
                messages.append(tool_message)
                if name == "finish" and "error" not in result:
                    _report_progress(
                        f"Ollama agent finished after {calls_used} tool call(s).",
                        progress_callback,
                    )
                    return {
                        "finish": result,
                        "tool_calls": calls_used,
                        "interaction_id": session_id,
                        "tool_trace": tool_trace,
                    }
        raise RuntimeError(
            f"Ollama model {model} did not finish within {MAX_TOOL_CALLS} tool calls."
        )
    finally:
        _report_progress(
            f"Ollama agent stopped after {time.monotonic() - started_at:.1f}s.",
            progress_callback,
        )

