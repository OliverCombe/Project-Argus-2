import plistlib
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PYTHON = BASE_DIR / ".venv" / "bin" / "python"

AGENTS_DIR = Path.home() / "Library" / "LaunchAgents"
LOG_DIR = Path.home() / "Library" / "Logs" / "ARGUS"

if not PYTHON.is_file():
    raise RuntimeError(
        f"Python interpreter not found: {PYTHON}"
    )

AGENTS_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)


def create_service(label, arguments, log_name):

    configuration = {
        "Label": label,

        "ProgramArguments": [
            str(PYTHON),
            *arguments
        ],

        "WorkingDirectory": str(BASE_DIR),

        "RunAtLoad": True,

        "KeepAlive": True,

        "ThrottleInterval": 10,

        "StandardOutPath": str(
            LOG_DIR / f"{log_name}.log"
        ),

        "StandardErrorPath": str(
            LOG_DIR / f"{log_name}.error.log"
        ),

        "EnvironmentVariables": {
            "PYTHONUNBUFFERED": "1"
        }
    }

    destination = AGENTS_DIR / f"{label}.plist"

    with destination.open("wb") as file:
        plistlib.dump(configuration, file)

    print(f"Created: {destination}")


if __name__ == "__main__":

    create_service(
        "com.argus.api",
        [
            "-m",
            "uvicorn",
            "api:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8000"
        ],
        "api"
    )

    create_service(
        "com.argus.bot",
        ["bot.py"],
        "bot"
    )

    print("\nARGUS service configurations created.")
