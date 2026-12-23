"""Generate zero-delay CMOS5L models for Icarus, which lacks timing checks."""

import re
import sys
from pathlib import Path


def functional_model(source):
    # The timing models drive delayed_* nets through $setuphold and $recrem.
    # With the specify blocks removed, connect each to its original input.
    source = re.sub(r"(?ms)^\s*specify\b.*?^\s*endspecify\b", "", source)

    def connect(match):
        nets = [net.strip() for net in match[1].split(",")]
        if not all(re.fullmatch(r"delayed_\w+", net) for net in nets):
            raise ValueError(f"unexpected delayed input declaration: {match[0]}")
        assigns = [f"    assign {net} = {net.removeprefix('delayed_')};" for net in nets]
        return "\n".join([match[0], *assigns])

    return re.sub(r"(?m)^[ \t]*wire (delayed_[^;]+);", connect, source)


if __name__ == "__main__":
    original, generated = map(Path, sys.argv[1:])
    generated.write_text(functional_model(original.read_text()))
