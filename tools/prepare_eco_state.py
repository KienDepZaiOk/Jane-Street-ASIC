"""Resolve the shipped ECO starting-state paths for the current checkout."""

import argparse
import json
from pathlib import Path


def relocate(value, directory):
    if isinstance(value, dict):
        return {key: relocate(item, directory) for key, item in value.items()}
    if value is None:
        return None
    if not isinstance(value, str) or not value.startswith("views/"):
        raise ValueError(f"Unexpected state view: {value}")
    path = directory / value
    if not path.is_file():
        raise FileNotFoundError(path)
    return str(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    state = json.loads(args.state.read_text())
    directory = args.state.resolve().parent
    resolved = {key: value if key == "metrics" else relocate(value, directory)
                for key, value in state.items()}
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(resolved, output, indent=2)


if __name__ == "__main__":
    main()
