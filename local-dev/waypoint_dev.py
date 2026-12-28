"""Explicit Waypoint development entrypoint; never serve a synthetic fallback.

No approved independent real owner-data runtime is currently present in this
checkout. This command must therefore exit unavailable without binding the
reserved socket, touching credentials, or starting OAuth. A future reviewed
runtime composition must itself own the foreground process and private socket.
"""
import sys
from pathlib import Path

SOCKET = Path("/run/local-plugin-dev/waypoint.sock")
READY_PATH = "/__local-dev/ready"


def main() -> int:
    # Neither a production runtime nor the disconnected framework study is an
    # independent development owner-data composition. Never bind a readiness
    # endpoint for either. Do not remove sockets belonging to other processes.
    print(
        "Waypoint development unavailable: an independently reviewed owner-scoped "
        "runtime and authorized development data adapters are not configured. "
        "No listener or OAuth flow was started.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
