import argparse
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, build_opener


HOST = "127.0.0.1"
ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
DIRECT_HTTP = build_opener(ProxyHandler({}))


def choose_port(requested, default):
    with socket.socket() as listener:
        candidates = [requested] if requested is not None else [default, 0]
        for port in candidates:
            try:
                listener.bind((HOST, port))
            except OSError:
                continue
            return listener.getsockname()[1]
    raise RuntimeError(f"Local port {requested or default} is unavailable.")


def launch(command, path, **settings):
    return subprocess.Popen(
        command, cwd=path, env={**os.environ, **settings},
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )


def wait_for_service(process, url, expected=200):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Service exited with code {process.returncode} before {url} was ready.")
        try:
            with DIRECT_HTTP.open(url, timeout=1) as response:
                if response.status == expected:
                    return
        except HTTPError as error:
            with error:
                if error.code == expected:
                    return
        except URLError:
            pass
        time.sleep(0.25)
    raise RuntimeError(f"Service did not become ready at {url}.")


def stop(process):
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def main():
    parser = argparse.ArgumentParser(description="Start the Elder-AI-System presentation locally.")
    parser.add_argument("--api-port", type=int)
    parser.add_argument("--web-port", type=int)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    for port in (args.api_port, args.web_port):
        if port is not None and not 1 <= port <= 65535:
            parser.error("Ports must be between 1 and 65535.")

    node = shutil.which("node")
    vite = FRONTEND / "node_modules/vite/bin/vite.js"
    if not node or not vite.is_file() or not (FRONTEND / "dist/index.html").is_file():
        print("Node.js, frontend dependencies or the build are missing. See docs/kan-31.md.", file=sys.stderr)
        return 1

    processes = []
    try:
        api_port = choose_port(args.api_port, 8000)
        api_origin = f"http://{HOST}:{api_port}"
        manager_code = secrets.token_urlsafe(32)
        processes.append(launch(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", HOST, "--port", str(api_port)],
            BACKEND, DATABASE_URL="sqlite:///./phase2-demo.db",
            JWT_SECRET_KEY=secrets.token_urlsafe(48), MANAGER_REGISTRATION_CODE=manager_code,
            OVERDUE_TASK_MONITOR_ENABLED="false",
        ))
        wait_for_service(processes[-1], f"{api_origin}/health/db")

        web_port = choose_port(args.web_port, 4173)
        web_origin = f"http://{HOST}:{web_port}"
        processes.append(launch(
            [node, vite, "preview", "--host", HOST, "--port", str(web_port), "--strictPort", "--bypass-lock"],
            FRONTEND, ELDER_API_PROXY=api_origin,
        ))
        wait_for_service(processes[-1], f"{web_origin}/")
        wait_for_service(processes[-1], f"{web_origin}/api/auth/me", expected=401)

        print(f"Demo URL: {web_origin}", flush=True)
        print(f"Local manager registration code: {manager_code}", flush=True)
        if not args.no_browser:
            webbrowser.open(web_origin)
        input("Press Enter to stop the demo. ")
    except (KeyboardInterrupt, EOFError):
        pass
    except (OSError, RuntimeError) as error:
        print(f"Demo startup failed: {error}", file=sys.stderr)
        return 1
    finally:
        for process in reversed(processes):
            stop(process)
    return 0


if __name__ == "__main__":
    sys.exit(main())
