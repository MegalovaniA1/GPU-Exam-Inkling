"""macOS child group watchdog. stdin is a private pipe owned by our UI process."""
import os
import select
import signal
import subprocess
import sys


def watch(command):
    # If the parent dies without its normal finally block, stdin receives EOF.
    # Keep both the llama server and Ollama's runners in their own process group.
    stopping = False

    def request_stop(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    child = subprocess.Popen(command, stdin=subprocess.DEVNULL, start_new_session=True)
    try:
        while not stopping and child.poll() is None:
            if select.select([0], [], [], 0.25)[0] and not os.read(0, 1):
                break
    finally:
        try:
            os.killpg(child.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            child.wait(4)
        except subprocess.TimeoutExpired:
            pass
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        child.wait()
    return child.returncode


if __name__ == '__main__':
    if sys.platform != 'darwin' or not sys.argv[1:]:
        raise SystemExit('请从独立答题入口启动。')
    raise SystemExit(watch(sys.argv[1:]))
