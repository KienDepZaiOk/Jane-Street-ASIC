"""Capture and independently check the SPI trigger on a programmed DE10-Standard."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import secrets
import subprocess
import sys


FPGA = Path(__file__).resolve().parent
sys.path.insert(0, str(FPGA.parent / "tools"))
from compile_protocol import compile_protocol
from spi_trigger import trigger_protocol


def plan(peer_bytes=None):
    commands, cases, images = [], {}, {}
    command, baseline = 0x52, 0x48
    for mode in range(4):
        profiles = [(baseline, 25)]
        # Compile the baseline before the host chooses the independent peer reply.
        initial = compile_protocol(trigger_protocol(command, baseline, 255, mode, 25))
        blind = peer_bytes[mode] if peer_bytes is not None else secrets.randbelow(256)
        while blind in (baseline, baseline ^ 1):
            if peer_bytes is not None:
                raise ValueError("Selected peer bytes must differ from both fixed replay baselines")
            blind = secrets.randbelow(256)
        profiles.extend([(blind, 25), (blind, 6)])
        variants = [initial] + [compile_protocol(trigger_protocol(command, value, 255, mode, half))
                                for value, half in profiles[1:]]
        for (expected, half), image, responses in zip(profiles, variants,
                                                     ([blind, baseline], [blind, blind ^ 1], [blind])):
            label = f"mode{mode}-{expected:02x}-{half}"
            images[label] = image
            for record in image["writes"]:
                commands.append(f"frame 01{record['address']:02x}{record['word']}")
            for response in responses:
                name = f"{label}-{response:02x}"
                cases[name] = {"mode": mode, "command": command, "expected": expected, "mask": 255,
                               "response": response, "half_cycles": half}
                commands.append(f"capture {name} {mode} {response}")
    return commands, cases, images


def decode_case(case, words, read):
    if len(words) != 128:
        raise ValueError("Expected a 512-sample FPGA capture")
    samples = [value for word in words for value in word.to_bytes(4, "little")]
    assert all(sample < 32 for sample in samples)
    mode, half = case["mode"], case["half_cycles"]
    end = 17 * half
    # Bits 0–4 are CS_N, SCK, MOSI, trigger and MISO, respectively.
    assert all((sample & 1) == int(i >= end) for i, sample in enumerate(samples))
    edges = [i for i in range(1, len(samples)) if (samples[i] ^ samples[i - 1]) & 2]
    assert edges == [i * half for i in range(1, 17)]
    assert [int(bool(samples[i] & 2)) for i in edges] == [(mode >> 1) ^ (i & 1) for i in range(1, 17)]
    sampling = edges[(mode & 1)::2]
    for mask, value in ((4, case["command"]), (16, case["response"])):
        assert [int(bool(samples[i] & mask)) for i in sampling] == [int(bit) for bit in f"{value:08b}"]
    match = case["response"] == case["expected"]
    assert [i for i, sample in enumerate(samples) if sample & 8] == (list(range(end, end + 8)) if match else [])
    assert read == (int(f"{case['response']:08b}"[::-1], 2) << 2, 0x56a309)
    changes = [(i * 20000, sample & 15) for i, sample in enumerate(samples)
               if i == 0 or (sample ^ samples[i - 1]) & 15]
    return dict(case, match=match, selected_to_release_ps=end * 20000, transitions_ps=changes,
                sample_count=len(samples), sample_period_nominal_ns=20, samples=samples)


def verify(stdout, cases):
    raw, read = {}, {}
    for line in stdout.splitlines():
        if line.startswith("RAW "):
            _, name, samples = line.split()
            assert name not in raw
            raw[name] = [int(word, 16) for word in samples.split(",")]
        if line.startswith("READ "):
            _, name, reply, guard = line.split()
            assert name not in read
            read[name] = (int(reply, 16), int(guard, 16))
    assert set(cases) == set(raw) == set(read)
    return [decode_case(case, raw[name], read[name]) for name, case in cases.items()]


def board_figure(outcomes):
    mode0 = [case for case in outcomes if case["mode"] == 0]
    missed, _, matched = mode0[:3]
    assert missed["response"] == matched["response"] and missed["half_cycles"] == matched["half_cycles"]
    x = lambda index: 130 + index * 1.83
    panels = []
    for case, top, label in ((missed, 56, "Before reload — no trigger"), (matched, 258, "After reload — eight high samples")):
        end = case["selected_to_release_ps"] // 20000
        panels.append(f'<text class="heading" x="16" y="{top}">{label}</text>')
        panels.append(f'<text x="16" y="{top + 22}">MOSI 0x{case["command"]:02X} · '
                      f'peer 0x{case["response"]:02X} · predicate 0x{case["expected"]:02X}</text>')
        marker = x(end)
        panels.append(f'<path class="guide" d="M{marker:.2f} {top + 35} v129"/>')
        panels.append(f'<text x="{marker:.2f}" y="{top + 182}" text-anchor="middle">CS released · sample {end}</text>')
        panels.append(f'<text x="130" y="{top + 182}">Sample 0</text>')
        for row, (name, bit) in enumerate((("CS_N", 0), ("SCK", 1), ("MOSI", 2), ("MISO", 4), ("TRIGGER", 3))):
            base = top + 55 + 24 * row
            states = [sample >> bit & 1 for sample in case["samples"]]
            path = [f"M{x(0):.2f} {base - 12 * states[0]}"]
            for i, (previous, current) in enumerate(zip(states, states[1:]), 1):
                if previous != current:
                    path.append(f"H{x(i):.2f} V{base - 12 * current}")
            path.append(f"H{x(len(states)):.2f}")
            style = ' class="trigger"' if bit == 3 else ""
            panels.append(f'<text x="16" y="{base}">{name}</text>')
            panels.append(f'<path{style} d="{" ".join(path)}"/>')
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 460">\n'
        '<style>text{font:13px monospace;fill:#13263a}.heading{font-weight:bold;font-size:17px}'
        'path{fill:none;stroke:#1d547e;stroke-width:1.5}.guide{stroke:#8797a5;stroke-dasharray:3 3}'
        '.trigger{stroke:#ac4719;stroke-width:2.4}</style>\n'
        '<rect width="100%" height="100%" fill="#fff"/>\n'
        '<text class="heading" x="16" y="24">DE10-Standard · internal FPGA capture · nominal 20 ns/sample</text>\n'
        + "\n".join(panels) + "\n</svg>\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--quartus-bin", required=True, type=Path)
    parser.add_argument("--cable", required=True)
    parser.add_argument("--peer", nargs=4, type=lambda text: int(text, 0), metavar="BYTE",
                        help="four peer bytes for an exact repeat, one per mode")
    args = parser.parse_args()
    if args.peer and any(not 0 <= peer <= 255 for peer in args.peer):
        parser.error("each peer value must fit a byte")
    sof = FPGA / "output_files/de10_spi.sof"
    sof_hash = sha256(sof.read_bytes()).hexdigest()
    output = args.output.resolve()
    output.mkdir(parents=True)
    commands, cases, images = plan(args.peer)
    script = output / "commands.txt"
    script.write_text("\n".join(commands) + "\n", encoding="ascii")
    (output / "cases.json").write_text(json.dumps(cases, indent=2) + "\n", encoding="utf-8")
    (output / "images.json").write_text(json.dumps(images, indent=2) + "\n", encoding="utf-8")
    executable = args.quartus_bin.resolve() / "quartus_stp.exe"
    result = subprocess.run([str(executable), "-t", str(FPGA / "run_capture.tcl"), args.cable, str(script)],
                            text=True, capture_output=True, timeout=900)
    (output / "jtag.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    result.check_returncode()
    if sha256(sof.read_bytes()).hexdigest() != sof_hash:
        raise RuntimeError("SOF changed during capture")
    outcomes = verify(result.stdout, cases)
    (output / "capture.json").write_text(json.dumps(outcomes, indent=2) + "\n", encoding="utf-8")
    (output / "capture.svg").write_text(board_figure(outcomes), encoding="utf-8")
    print(f"Verified {len(outcomes)} FPGA transfers; {sum(case['match'] for case in outcomes)} matches")
    print(f"SOF SHA-256 {sof_hash}")


if __name__ == "__main__":
    main()
