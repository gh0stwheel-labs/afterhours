"""An isolated reviewer reads one queue, submits both sides of each assigned pair."""

import argparse
import json
import time
from pathlib import Path

from afterhours.blind_pilot import read
from afterhours.contracts import digest
from afterhours.jury import check_answer as validate
from afterhours.review import publish


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("command", choices=("wait", "submit"))
    parser.add_argument("ident", nargs="?")
    parser.add_argument("verdict", nargs="?")
    args = parser.parse_args()
    folder = args.folder
    if args.command == "submit":
        packet = read(folder / (args.ident + ".task.json"))
        answer = dict(id=args.ident, digest=digest(packet), verdict=json.loads(args.verdict))
        validate(packet, answer)
        publish(folder / (args.ident + ".answer.json"), answer)
        print("Saved")
        return
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        if (folder / "DONE").exists():
            print("DONE")
            return
        for path in sorted(folder.glob("*.task.json")):
            if not (folder / (path.name.split(".")[0] + ".answer.json")).exists():
                print(json.dumps(read(path), ensure_ascii=False))
                return
        time.sleep(1)
    print("WAIT")


if __name__ == "__main__":
    main()
