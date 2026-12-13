from pathlib import Path
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from database.importer import sync_outputs


PROJECT_ROOT = Path(__file__).resolve().parent
PYTHON_VERSION = "3.13"
VENV_DIR = PROJECT_ROOT / ".venv-py313"
OLLAMA_MODEL = "qwen2.5:7b"


def get_venv_python():
    """Return the Python executable inside the project virtual environment."""

    if sys.platform == "win32":
        return VENV_DIR / "Scripts" / "python.exe"

    return VENV_DIR / "bin" / "python"


def get_ollama_executable():
    """Locate the Ollama CLI even when its install directory is not on PATH."""

    executable = shutil.which("ollama")
    if executable:
        return Path(executable)

    candidate_paths = [
        Path.home() / "AppData" / "Local" / "Programs" / "Ollama" / "ollama.exe",
        Path("C:/Program Files/Ollama/ollama.exe"),
    ]
    for candidate in candidate_paths:
        if candidate.is_file():
            return candidate

    return None


def check_ollama_prerequisites():
    """Stop with setup instructions unless Ollama and its model are ready."""

    executable = get_ollama_executable()
    if executable is None:
        raise RuntimeError(
            "Ollama is required for the data-quality agent but is not installed. "
            "Install it from https://ollama.com/download, then rerun this pipeline."
        )

    try:
        result = subprocess.run(
            [str(executable), "list"],
            check=True,
            capture_output=True,
            text=True,
            cwd=PROJECT_ROOT,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        detail = getattr(error, "stderr", None) or str(error)
        raise RuntimeError(
            "Ollama is installed, but its local service is not available. "
            "Start the Ollama application and rerun the pipeline. "
            f"Details: {detail.strip()}"
        ) from error

    installed_models = {
        line.split()[0]
        for line in result.stdout.splitlines()[1:]
        if line.split()
    }
    if OLLAMA_MODEL not in installed_models:
        raise RuntimeError(
            f"The required Ollama model '{OLLAMA_MODEL}' is not downloaded. "
            f"Open a terminal and run: \"{executable}\" pull {OLLAMA_MODEL}"
        )


PIPELINE_STAGES = [
    (
        "Incremental Service Request Ingestion",
        "ingestion.incremental_service_requests",
    ),
    (
        "Incremental Data Quality Processing",
        "ingestion.process_incremental_service_requests",
    ),
    (
        "Rolling Reconciliation Snapshot",
        "ingestion.reconciliation_snapshot",
    ),
    (
        "Reconciliation Change Detection",
        "ingestion.compare_reconciliation_snapshot",
    ),
    (
        "Canonical Current-State Upsert",
        "ingestion.reconcile_service_requests",
    ),
]


def run_stage(stage_number, title, module_name):
    """
    Run one CitySignal pipeline stage.

    The pipeline stops immediately if any stage fails.
    """

    print()
    print("=" * 70)
    print(
        f"CITYSIGNAL STAGE {stage_number}: {title}"
    )
    print("=" * 70)

    subprocess.run(
        [
            str(get_venv_python()),
            "-m",
            module_name,
        ],
        check=True,
        cwd=PROJECT_ROOT,
    )


def install_requirements():
    """Create an isolated environment and install all pipeline requirements."""

    requirements_file = PROJECT_ROOT / "requirements.txt"
    venv_python = get_venv_python()

    print()
    if not venv_python.exists():
        uv_executable = shutil.which("uv")
        py_launcher = shutil.which("py")
        python_313 = shutil.which("python3.13")

        print(f"Creating project virtual environment with Python {PYTHON_VERSION}...")
        if uv_executable:
            subprocess.run(
                [
                    uv_executable,
                    "venv",
                    "--python",
                    PYTHON_VERSION,
                    str(VENV_DIR),
                ],
                check=True,
                cwd=PROJECT_ROOT,
            )
        elif py_launcher:
            subprocess.run(
                [
                    py_launcher,
                    "-3.13",
                    "-m",
                    "venv",
                    str(VENV_DIR),
                ],
                check=True,
                cwd=PROJECT_ROOT,
            )
        elif python_313:
            subprocess.run(
                [
                    python_313,
                    "-m",
                    "venv",
                    str(VENV_DIR),
                ],
                check=True,
                cwd=PROJECT_ROOT,
            )
        elif sys.version_info[:2] == (3, 13):
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "venv",
                    str(VENV_DIR),
                ],
                check=True,
                cwd=PROJECT_ROOT,
            )
        else:
            raise RuntimeError(
                "CitySignal dependencies need Python 3.13 for available pandas "
                "wheels. Install Python 3.13, or make the `uv` command "
                "available so the runner can provision it automatically."
            )

    installed_version = subprocess.run(
        [
            str(venv_python),
            "-c",
            "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')",
        ],
        check=True,
        capture_output=True,
        text=True,
        cwd=PROJECT_ROOT,
    ).stdout.strip()

    if installed_version != PYTHON_VERSION:
        raise RuntimeError(
            f"The project environment uses Python {installed_version}; "
            f"Python {PYTHON_VERSION} is required. Remove {VENV_DIR} and rerun."
        )

    print("Installing pipeline requirements into the project environment...")

    subprocess.run(
        [
            str(venv_python),
            "-m",
            "pip",
            "install",
            "-r",
            str(requirements_file),
        ],
        check=True,
        cwd=PROJECT_ROOT,
    )


def run_citysignal_pipeline():
    """
    Run the complete CitySignal Service Requests
    monitoring and data-quality workflow.

    Flow:
    1. Incremental ingestion
    2. Data-quality processing
    3. Rolling reconciliation snapshot
    4. Change detection
    5. Canonical current-state upsert
    """

    start_time = datetime.now(
        timezone.utc
    )

    print()
    print("=" * 70)
    print("CITYSIGNAL MONITORING PIPELINE")
    print("=" * 70)

    print(
        "Started UTC:",
        start_time.isoformat(),
    )

    try:

        check_ollama_prerequisites()
        install_requirements()

        for stage_number, (
            title,
            module_name,
        ) in enumerate(
            PIPELINE_STAGES,
            start=1,
        ):

            run_stage(
                stage_number,
                title,
                module_name,
            )

        print()
        print("Importing pipeline outputs into the shared CitySignal database...")
        sync_outputs(project_dir=PROJECT_ROOT)

    except RuntimeError as error:
        print()
        print("=" * 70)
        print("CITYSIGNAL PIPELINE STOPPED")
        print("=" * 70)
        print(error)
        raise SystemExit(1) from error

    except subprocess.CalledProcessError as error:

        print()
        print("=" * 70)
        print("CITYSIGNAL PIPELINE STOPPED")
        print("=" * 70)

        print(
            "Failed command:",
            subprocess.list2cmdline(error.cmd),
        )

        print(
            "Exit code:",
            error.returncode,
        )

        raise SystemExit(
            error.returncode
        )

    end_time = datetime.now(
        timezone.utc
    )

    duration = (
        end_time
        - start_time
    )

    print()
    print("=" * 70)
    print(
        "CITYSIGNAL MONITORING PIPELINE COMPLETE"
    )
    print("=" * 70)

    print(
        "Finished UTC:",
        end_time.isoformat(),
    )

    print(
        "Duration:",
        duration,
    )

    print()
    print(
        "Incremental ingestion: OK"
    )

    print(
        "Data Quality Pipeline: OK"
    )

    print(
        "Rolling reconciliation: OK"
    )

    print(
        "Canonical current state: OK"
    )


if __name__ == "__main__":
    run_citysignal_pipeline()