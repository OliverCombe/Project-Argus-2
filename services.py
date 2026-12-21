import argparse
import os
import subprocess
from pathlib import Path

DOMAIN = f"gui/{os.getuid()}"

AGENTS_DIR = Path.home() / "Library" / "LaunchAgents"

SERVICES = {
    "api": "com.argus.api",
    "bot": "com.argus.bot"
}


def execute(*arguments):

    return subprocess.run(
        ["launchctl", *arguments],
        check=False,
    ).returncode


def start(service):

    label = SERVICES[service]

    target = f"{DOMAIN}/{label}"
    result = subprocess.run(
        ["launchctl", "print", target],
        capture_output=True, text=True, check=False,
    )
    if result.returncode == 0:
        state = next(
            (line.strip() for line in result.stdout.splitlines()
             if line.strip().startswith("state = ")), ""
        )
        if state == "state = running":
            print("ALREADY RUNNING")
            return 0
        print("Already registered; requesting start.")
        return execute("kickstart", target)

    if result.returncode != 113 and "could not find service" not in result.stderr.lower():
        print(f"Cannot inspect service (launchctl exit {result.returncode}).")
        return 1

    configuration = AGENTS_DIR / f"{label}.plist"

    if not configuration.exists():
        print(f"Missing configuration: {configuration}")
        return 1

    return execute(
        "bootstrap",
        DOMAIN,
        str(configuration)
    )


def stop(service):

    label = SERVICES[service]

    return execute(
        "bootout",
        f"{DOMAIN}/{label}"
    )


def restart(service):

    label = SERVICES[service]

    return execute(
        "kickstart",
        "-k",
        f"{DOMAIN}/{label}"
    )


def status(service):

    label = SERVICES[service]

    return execute(
        "print",
        f"{DOMAIN}/{label}"
    )


if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="ARGUS Service Manager"
    )

    parser.add_argument(
        "action",
        choices=[
            "start",
            "stop",
            "restart",
            "status"
        ]
    )

    parser.add_argument(
        "service",
        choices=["api", "bot", "all"],
        default="all",
        nargs="?"
    )

    args = parser.parse_args()

    actions = {
        "start": start,
        "stop": stop,
        "restart": restart,
        "status": status
    }

    selected = (
        list(SERVICES)
        if args.service == "all"
        else [args.service]
    )

    if args.action == "stop":
        selected.reverse()

    results = []

    for service in selected:

        print(
            f"\nARGUS | {args.action.upper()} | "
            f"{service.upper()}",
            flush=True
        )

        results.append(
            actions[args.action](service)
        )

    raise SystemExit(
        1 if any(results) else 0
    )
