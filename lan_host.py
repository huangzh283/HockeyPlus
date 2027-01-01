#!/usr/bin/env python3
"""Host a HOCKEY+ LAN match.

Opens the in-game hosting lobby, shows this computer's address, and waits for
one challenger.  The host plays RED (north).

    python lan_host.py
    python lan_host.py --port 50007
"""

from __future__ import annotations

import argparse
import sys


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="lan_host.py",
        description="Host a HOCKEY+ LAN match (you play RED). Share the address shown in the lobby.",
    )
    parser.add_argument("--port", type=int, default=50007,
                        help="TCP port to listen on (default: 50007)")
    parser.add_argument("--mute", action="store_true", help="start with sound effects muted")
    args = parser.parse_args(argv)
    if not (1 <= args.port <= 65535):
        parser.error("--port must be between 1 and 65535")

    try:
        import hockey
    except ModuleNotFoundError as exc:
        if exc.name == "pygame":
            print("HOCKEY+ needs pygame-ce. Install it with:\n"
                  "    python -m pip install -r requirements.txt", file=sys.stderr)
            return 1
        raise

    launch_args = ["--host", "--port", str(args.port)]
    if args.mute:
        launch_args.append("--mute")
    return hockey.main(launch_args)


if __name__ == "__main__":
    raise SystemExit(main())
