#!/usr/bin/env python3
"""Join a HOCKEY+ LAN match.

Pass the host address shown in the host's lobby to connect straight away
(you play BLUE, south).  With no address, the in-game Join screen opens and
lists nearby rinks it discovers on the local network.

    python lan_join.py 192.168.1.42
    python lan_join.py 192.168.1.42:50007
    python lan_join.py                 # open the Join LAN Game screen
"""

from __future__ import annotations

import argparse
import sys


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="lan_join.py",
        description="Join a HOCKEY+ LAN match (you play BLUE). "
                    "With no address, the in-game Join screen opens.",
    )
    parser.add_argument("address", nargs="?", metavar="HOST[:PORT]",
                        help="host address, for example 192.168.1.42 or 192.168.1.42:50007")
    parser.add_argument("--port", type=int, default=50007,
                        help="default port when the address has no :PORT (default: 50007)")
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

    if args.address:
        launch_args = ["--join", args.address, "--port", str(args.port)]
    else:
        launch_args = ["--open-join", "--port", str(args.port)]
    if args.mute:
        launch_args.append("--mute")
    return hockey.main(launch_args)


if __name__ == "__main__":
    raise SystemExit(main())
