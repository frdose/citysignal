"""Validation and bounded execution of generated forecasting code."""

from __future__ import annotations

import ast
import importlib
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

try:
    from dotenv import load_dotenv
except ModuleNotFoundError as error:
    if error.name != "dotenv":
        raise
    load_dotenv = None


DEFAULT_OLLAMA_URL = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = "qwen3:8b"
MAX_GENERATED_CODE_LENGTH = 16_000
MAX_GENERATED_AST_NODES = 2_000
MAX_GENERATED_EXECUTION_SECONDS = 30.0
MAX_GENERATED_EXECUTION_LINES = 100_000
MAX_FORECAST_HORIZON = 120


def _load_ollama_settings_from_env_file(env_path: Path) -> None:
    if not env_path.is_file():
        return

    for line in env_path.read_text(encoding="utf-8-sig").splitlines():
        entry = line.strip()
        if entry.startswith("export "):
            entry = entry[7:].lstrip()
        key, separator, value = entry.partition("=")
        key = key.strip()
        if not separator or not key.startswith("CITYSIGNAL_OLLAMA_"):
            continue

        value = value.strip()
        if value.startswith(("'", '"')):
            quote = value[0]
            closing_quote = value.find(quote, 1)
            if closing_quote >= 0:
                value = value[1:closing_quote]
        else:
            value = value.split(" #", maxsplit=1)[0].rstrip()
        os.environ.setdefault(key, value)


_PROJECT_ENV_PATH = Path(__file__).resolve().parents[1] / ".env"
if os.environ.get("CITYSIGNAL_FORECAST_WORKER") != "1":
    if load_dotenv is not None:
        load_dotenv(dotenv_path=_PROJECT_ENV_PATH)
    else:
        _load_ollama_settings_from_env_file(_PROJECT_ENV_PATH)


def _env_number(name: str, default: int) -> int:
    value = os.environ.get(name, "").strip()
    if not value:
        return default
    try:
        number = int(float(value))
    except ValueError as error:
        raise RuntimeError(f"{name} must be a number, not {value!r}.") from error
    if number <= 0:
        raise RuntimeError(f"{name} must be positive.")
    return number


# Local Ollama settings; override in the environment or the project-root .env.
OLLAMA_URL = (
    os.environ.get("CITYSIGNAL_OLLAMA_URL", "").strip() or DEFAULT_OLLAMA_URL
).rstrip("/")
AGENT_MODEL = os.environ.get("CITYSIGNAL_OLLAMA_MODEL", "").strip() or DEFAULT_OLLAMA_MODEL
# Local CPU/GPU inference is far slower than a hosted API, so the per-response
# and whole-loop limits are larger than the former 60 s / 10 min hosted-API limits.
OLLAMA_REQUEST_TIMEOUT_SECONDS = _env_number(
    "CITYSIGNAL_OLLAMA_REQUEST_TIMEOUT_SECONDS", 600
)
OLLAMA_MAX_LOOP_SECONDS = _env_number("CITYSIGNAL_OLLAMA_MAX_LOOP_SECONDS", 10800)
# Ollama's default 4k context is too small for the tool results in this loop.
OLLAMA_NUM_CTX = _env_number("CITYSIGNAL_OLLAMA_NUM_CTX", 16384)
# Layers to offload to the GPU; 0 runs on CPU only (e.g. when the GPU driver is
# too old for Ollama's CUDA build). Unset leaves the choice to Ollama.
_NUM_GPU = os.environ.get("CITYSIGNAL_OLLAMA_NUM_GPU", "").strip()
OLLAMA_NUM_GPU = int(_NUM_GPU) if _NUM_GPU.isdigit() else None
OLLAMA_THINK = os.environ.get("CITYSIGNAL_OLLAMA_THINK", "false").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}


def _safe_range(*args: int) -> range:
    result = range(*args)
    if len(result) > 10_000:
        raise ValueError("Generated forecasting loops are limited to 10,000 steps.")
    return result


if __name__ == "__main__":
    raise SystemExit(
        "forecast_agent.py is an internal module, not the pipeline entry point. "
        "Run `python .\\run_citysignal_forecasting_pipepline.py` from the project root."
    )


_SAFE_BUILTINS = {
    "abs": abs,
    "float": float,
    "int": int,
    "len": len,
    "list": list,
    "max": max,
    "min": min,
    "range": _safe_range,
    "round": round,
    "sum": sum,
}
_SAFE_MATH_FUNCTIONS = {
    "ceil",
    "cos",
    "exp",
    "floor",
    "log",
    "log1p",
    "sin",
    "sqrt",
    "tan",
}
_SAFE_IMPORTS = {
    "numpy": {
        "module": {"np"},
        "symbols": set(),
    },
    "sklearn.linear_model": {
        "module": set(),
        "symbols": {
            "ElasticNet",
            "Lasso",
            "LinearRegression",
            "Ridge",
        },
    },
    "sklearn.ensemble": {
        "module": set(),
        "symbols": {
            "ExtraTreesRegressor",
            "GradientBoostingRegressor",
            "HistGradientBoostingRegressor",
            "RandomForestRegressor",
        },
    },
    "sklearn.preprocessing": {
        "module": set(),
        "symbols": {"MinMaxScaler", "PolynomialFeatures", "StandardScaler"},
    },
    "statsmodels.tsa.arima.model": {
        "module": set(),
        "symbols": {"ARIMA"},
    },
    "statsmodels.tsa.holtwinters": {
        "module": set(),
        "symbols": {"ExponentialSmoothing", "Holt", "SimpleExpSmoothing"},
    },
    "xgboost": {
        "module": set(),
        "symbols": {"XGBRegressor"},
    },
}
_SAFE_MODULE_ATTRIBUTES = {
    "numpy": {
        "abs",
        "arange",
        "array",
        "asarray",
        "clip",
        "concatenate",
        "cos",
        "diff",
        "exp",
        "isfinite",
        "linspace",
        "log",
        "maximum",
        "mean",
        "median",
        "minimum",
        "ones",
        "polyfit",
        "polyval",
        "quantile",
        "sin",
        "sqrt",
        "std",
        "sum",
        "zeros",
    },
}
_SAFE_MODEL_METHODS = {
    "append",
    "astype",
    "conf_int",
    "fit",
    "fit_transform",
    "flatten",
    "forecast",
    "get_forecast",
    "inverse_transform",
    "predict",
    "reshape",
    "ravel",
    "score",
    "set_params",
    "tolist",
    "transform",
}
_SAFE_STRING_CONSTANTS = {
    "add",
    "additive",
    "constant",
    "estimated",
    "linear",
    "mul",
    "multiplicative",
    "seasonal",
    "trend",
}
_SAFE_AST_NODES = {
    ast.Add,
    ast.And,
    ast.Assign,
    ast.AugAssign,
    ast.BinOp,
    ast.BoolOp,
    ast.Compare,
    ast.Div,
    ast.Eq,
    ast.Expr,
    ast.For,
    ast.FunctionDef,
    ast.Gt,
    ast.GtE,
    ast.If,
    ast.IfExp,
    ast.Load,
    ast.Lt,
    ast.LtE,
    ast.Mod,
    ast.Mult,
    ast.Name,
    ast.Not,
    ast.NotEq,
    ast.Or,
    ast.Return,
    ast.Store,
    ast.Sub,
    ast.Subscript,
    ast.Slice,
    ast.UnaryOp,
    ast.USub,
    ast.UAdd,
    ast.Constant,
    ast.Call,
    ast.Attribute,
    ast.List,
    ast.ListComp,
    ast.Tuple,
    ast.Import,
    ast.ImportFrom,
    ast.alias,
    ast.keyword,
}


class _GeneratedCodeValidator(ast.NodeVisitor):
    def __init__(self) -> None:
        self.module_aliases: dict[str, str] = {"math": "math"}
        self.imported_symbols: set[str] = set()
        self.reserved_names = {"forecast", "series", "horizon", "seasonal_period"}

    def generic_visit(self, node: ast.AST) -> None:
        if type(node) not in _SAFE_AST_NODES and not isinstance(
            node,
            (
                ast.Module,
                ast.arguments,
                ast.arg,
                ast.operator,
                ast.unaryop,
                ast.boolop,
                ast.cmpop,
                ast.expr_context,
                ast.comprehension,
            ),
        ):
            raise ValueError(
                f"Generated forecasting code uses prohibited syntax: "
                f"{type(node).__name__}."
            )
        super().generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        if (
            node.name != "forecast"
            or node.decorator_list
            or node.args.posonlyargs
            or node.args.kwonlyargs
            or node.args.vararg
            or node.args.kwarg
            or node.args.defaults
            or [argument.arg for argument in node.args.args]
            != ["series", "horizon", "seasonal_period"]
        ):
            raise ValueError(
                "Generated code must define only forecast(series, horizon, "
                "seasonal_period), with no decorators or default arguments."
            )
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name) -> None:
        if node.id.startswith("__"):
            raise ValueError("Generated code cannot access private Python names.")
        if isinstance(node.ctx, ast.Store) and node.id in self.reserved_names:
            raise ValueError(
                f"Generated forecasting code cannot overwrite reserved name {node.id!r}."
            )

    def visit_Attribute(self, node: ast.Attribute) -> None:
        if not self._is_approved_attribute(node):
            raise ValueError(
                f"Generated code cannot access attribute {node.attr!r}; "
                "only approved numerical-library APIs and model methods are allowed."
            )
        self.generic_visit(node)

    def _is_approved_attribute(self, node: ast.Attribute) -> bool:
        if not isinstance(node.ctx, ast.Load):
            return False
        if isinstance(node.value, ast.Name):
            module_name = self.module_aliases.get(node.value.id)
            if module_name:
                if module_name == "math":
                    return node.attr in _SAFE_MATH_FUNCTIONS
                return node.attr in _SAFE_MODULE_ATTRIBUTES.get(module_name, set())
            if node.value.id == "series":
                return False
            return node.attr in _SAFE_MODEL_METHODS
        if isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute):
            return (
                node.attr in _SAFE_MODEL_METHODS
                and self._is_approved_attribute(node.value.func)
            )
        if isinstance(node.value, ast.Call) and isinstance(
            node.value.func, ast.Name
        ):
            return (
                node.attr in _SAFE_MODEL_METHODS
                and node.value.func.id in self.imported_symbols
            )
        return False

    def visit_Call(self, node: ast.Call) -> None:
        function = node.func
        if isinstance(function, ast.Name):
            if (
                function.id not in _SAFE_BUILTINS
                and function.id not in self.imported_symbols
            ):
                raise ValueError(
                    f"Generated code cannot call function {function.id!r}."
                )
        elif not isinstance(function, ast.Attribute) or not self._is_approved_attribute(
            function
        ):
            raise ValueError("Generated code contains a prohibited function call.")
        if any(keyword.arg is None for keyword in node.keywords):
            raise ValueError("Generated code cannot unpack call arguments.")
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            package = _SAFE_IMPORTS.get(alias.name)
            if package is None or not package["module"]:
                raise ValueError(
                    f"Generated code cannot import module {alias.name!r}. Only "
                    "`import numpy as np` is allowed as a module import; use "
                    "`from <module> import <name>` for: "
                    f"{', '.join(m for m in sorted(_SAFE_IMPORTS) if m != 'numpy')}."
                )
            local_name = alias.asname or alias.name.split(".")[0]
            self.module_aliases[local_name] = alias.name
            self.reserved_names.add(local_name)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.level or node.module is None:
            raise ValueError("Generated code cannot use relative imports.")
        package = _SAFE_IMPORTS.get(node.module)
        if package is None:
            raise ValueError(
                f"Generated code cannot import from module {node.module!r}. "
                f"Allowed modules: {', '.join(sorted(_SAFE_IMPORTS))}; compute "
                "metrics yourself with numpy if needed."
            )
        for alias in node.names:
            if alias.name == "*" or alias.name not in package["symbols"]:
                raise ValueError(
                    f"Generated code cannot import {alias.name!r} from "
                    f"{node.module!r}. Allowed from {node.module!r}: "
                    f"{', '.join(sorted(package['symbols']))}."
                )
            local_name = alias.asname or alias.name
            self.imported_symbols.add(local_name)
            self.reserved_names.add(local_name)

    def visit_Constant(self, node: ast.Constant) -> None:
        if isinstance(node.value, (bytes, complex)) or node.value is None:
            raise ValueError("Generated code contains an unsupported constant.")
        if isinstance(node.value, str) and (
            len(node.value) > 128 or node.value not in _SAFE_STRING_CONSTANTS
        ):
            raise ValueError(
                "Generated code may use only short, approved model-option strings."
            )
        if isinstance(node.value, int) and abs(node.value) > 1_000_000:
            raise ValueError("Generated code contains an oversized integer constant.")


# A working pattern for small local models to adapt: scikit-learn needs 2-D X,
# and the function must return a flat list of floats.
GENERATED_CODE_EXAMPLE = '''import numpy as np
from sklearn.linear_model import Ridge

def forecast(series, horizon, seasonal_period):
    values = list(series)
    ratios = []
    for index in range(seasonal_period, len(values)):
        ratios.append(values[index] / max(values[index - seasonal_period], 1.0))
    rows = []
    targets = []
    for index in range(1, len(ratios)):
        rows.append([ratios[index - 1]])
        targets.append(ratios[index])
    model = Ridge(alpha=1.0)
    model.fit(np.asarray(rows), np.asarray(targets))
    history = list(values)
    ratio = ratios[len(ratios) - 1]
    predictions = []
    for step in range(horizon):
        ratio = float(model.predict(np.asarray([ratio]).reshape(1, -1))[0])
        ratio = min(max(ratio, 0.5), 2.0)
        value = history[len(history) - seasonal_period] * ratio
        predictions.append(float(value))
        history.append(value)
    return predictions
'''


def describe_generated_code_contract() -> str:
    """Summarize the sandbox rules, built from the allowlists the validator enforces."""

    imports = []
    for module, allowed in _SAFE_IMPORTS.items():
        if allowed["module"]:
            imports.append(f"import {module} as {sorted(allowed['module'])[0]}")
        if allowed["symbols"]:
            imports.append(f"from {module} import {', '.join(sorted(allowed['symbols']))}")
    return (
        "Sandbox rules (code that breaks them is rejected before it runs): "
        "the code may contain only import lines and one "
        "`def forecast(series, horizon, seasonal_period):` that returns a list of "
        "exactly `horizon` finite floats. `series` is a plain Python list of floats "
        "(not pandas), oldest first. Allowed imports, nothing else (no pandas, scipy, "
        "sklearn.metrics, statsmodels.api): " + "; ".join(imports) + ". "
        "numpy functions allowed: np." + ", np.".join(sorted(_SAFE_MODULE_ATTRIBUTES["numpy"])) + ". "
        "math functions allowed without import: math." + ", math.".join(sorted(_SAFE_MATH_FUNCTIONS)) + ". "
        "Built-in functions allowed: " + ", ".join(sorted(_SAFE_BUILTINS)) + ". "
        "Model methods allowed: ." + ", .".join(sorted(_SAFE_MODEL_METHODS)) + ". "
        "String literals may only be: " + ", ".join(repr(s) for s in sorted(_SAFE_STRING_CONSTANTS)) + ". "
        "Not allowed: None, classes, lambdas, while loops, try/except, dict or set "
        "literals, break/continue, "
        "attributes or methods on `series`, assigning to series/horizon/seasonal_period, "
        "default arguments, and names starting with __. "
        "scikit-learn and XGBoost need a 2-D feature array: build rows of lagged values "
        "and use np.asarray(rows), and reshape a single row with .reshape(1, -1). "
        "Working example to adapt (change the features or estimator, keep the structure):\n"
        + GENERATED_CODE_EXAMPLE
    )


def validate_generated_forecaster(source: str) -> ast.Module:
    """Parse and reject generated code that escapes the forecasting sandbox."""

    if len(source) > MAX_GENERATED_CODE_LENGTH:
        raise ValueError("Generated forecasting code exceeds the permitted size.")
    try:
        tree = ast.parse(source, mode="exec")
    except SyntaxError as error:
        raise ValueError(
            f"Generated forecasting code has invalid Python syntax: {error}"
        ) from error
    if (
        sum(isinstance(node, ast.FunctionDef) for node in tree.body) != 1
        or any(
            not isinstance(node, (ast.FunctionDef, ast.Import, ast.ImportFrom))
            for node in tree.body
        )
        or sum(1 for _ in ast.walk(tree)) > MAX_GENERATED_AST_NODES
    ):
        raise ValueError(
            "Generated code must contain exactly one small forecast function."
        )
    _GeneratedCodeValidator().visit(tree)
    return tree


def run_generated_forecaster(
    source: str,
    series: list[float],
    horizon: int,
    seasonal_period: int,
) -> list[float]:
    """Run validated generated code with restricted builtins and execution limits."""

    if not 1 <= horizon <= MAX_FORECAST_HORIZON:
        raise ValueError(
            f"Generated forecasting horizon must be between 1 and "
            f"{MAX_FORECAST_HORIZON}."
        )
    if not 1 <= seasonal_period <= MAX_FORECAST_HORIZON:
        raise ValueError(
            f"Generated forecasting seasonal period must be between 1 and "
            f"{MAX_FORECAST_HORIZON}."
        )
    if not series or not all(math.isfinite(value) for value in series):
        raise ValueError("Generated forecaster requires finite, non-empty history.")

    tree = validate_generated_forecaster(source)
    safe_builtins = dict(_SAFE_BUILTINS)
    safe_builtins["__import__"] = _safe_import
    namespace = {
        "__builtins__": safe_builtins,
        "math": math,
    }
    code = compile(tree, "<llm-generated-forecast>", "exec")
    exec(code, namespace)
    forecast_function = namespace["forecast"]
    started = time.monotonic()
    line_count = 0

    def execution_budget(frame, event, _arg):
        nonlocal line_count
        if (
            event == "line"
            and frame.f_code.co_filename == "<llm-generated-forecast>"
        ):
            line_count += 1
            if (
                line_count > MAX_GENERATED_EXECUTION_LINES
                or time.monotonic() - started > MAX_GENERATED_EXECUTION_SECONDS
            ):
                raise TimeoutError(
                    "Generated forecasting code exceeded its execution budget."
                )
        return execution_budget

    previous_trace = sys.gettrace()
    sys.settrace(execution_budget)
    try:
        predictions = forecast_function(list(series), horizon, seasonal_period)
    finally:
        sys.settrace(previous_trace)
    if (
        not isinstance(predictions, (list, tuple))
        or len(predictions) != horizon
        or any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            for value in predictions
        )
    ):
        if isinstance(predictions, (list, tuple)):
            first = predictions[0] if predictions else None
            received = (
                f"a {type(predictions).__name__} of length {len(predictions)} whose "
                f"first item is {type(first).__name__}"
            )
        else:
            received = f"a {type(predictions).__name__}"
        raise ValueError(
            f"Generated forecaster must return a flat list of exactly {horizon} "
            f"finite floats, but returned {received}. For a numpy or 2-D result use "
            "`return [float(v) for v in np.asarray(predictions).ravel()[:horizon]]`."
        )
    return [float(value) for value in predictions]


def _safe_import(
    name: str,
    globals: dict[str, object] | None = None,
    locals: dict[str, object] | None = None,
    fromlist: tuple[str, ...] = (),
    level: int = 0,
) -> object:
    if level or name not in _SAFE_IMPORTS:
        raise ImportError(f"Generated forecasting code cannot import {name!r}.")
    allowed_symbols = _SAFE_IMPORTS[name]["symbols"]
    if any(symbol not in allowed_symbols for symbol in (fromlist or ())):
        raise ImportError(
            f"Generated forecasting code cannot import symbols from {name!r}."
        )
    return importlib.import_module(name)


def ensure_agent_available(model: str = AGENT_MODEL) -> None:
    """Require a reachable local Ollama server that has the agent model pulled."""

    try:
        with urllib.request.urlopen(f"{OLLAMA_URL}/api/tags", timeout=10) as response:
            installed = json.load(response).get("models", [])
    except (urllib.error.URLError, OSError, ValueError) as error:
        raise RuntimeError(
            f"Ollama is not reachable at {OLLAMA_URL} ({error}). Install Ollama, "
            "start it (for example `ollama serve`), or set CITYSIGNAL_OLLAMA_URL."
        ) from error
    names = {
        name
        for entry in installed
        for name in (entry.get("name"), entry.get("model"))
        if isinstance(name, str)
    }
    if model not in names and f"{model}:latest" not in names:
        raise RuntimeError(
            f"Ollama model {model!r} is not installed at {OLLAMA_URL}. "
            f"Run `ollama pull {model}` or set CITYSIGNAL_OLLAMA_MODEL."
        )
