"""Audit the portable signoff evidence and clean-source replay."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from xml.etree import ElementTree as ET


def check(condition, description):
    if not condition:
        raise ValueError(description)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def cases(paths, expected):
    executed = [case for path in paths for case in ET.parse(path).iter('testcase')
                if case.find('skipped') is None]
    check(len(executed) == expected, f'Expected {expected} executed cases')
    check(all(case.find('error') is None and case.find('failure') is None for case in executed), 'Failed XML case')
    return Counter(case.attrib['name'] for case in executed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bundle', type=Path)
    args = parser.parse_args()
    bundle = args.bundle.resolve()
    evidence = bundle / 'signoff'
    files = {}
    for line in (bundle / 'SHA256SUMS').read_text().splitlines():
        checksum, name = line.split('  ', 1)
        path = (bundle / name).resolve()
        check(path.is_relative_to(bundle) and name not in files, f'Invalid manifest entry: {name}')
        check(digest(path) == checksum, f'Hash mismatch: {name}')
        files[name] = checksum
    check(set(files) == {path.relative_to(bundle).as_posix() for path in bundle.rglob('*')
                         if path.is_file() and path != bundle / 'SHA256SUMS'}, 'Bundle inventory mismatch')

    release = json.loads((bundle / 'release.json').read_text())
    for name, checksum in release['signed_off_artifacts'].items():
        check(files[f'signoff/artifacts/{name}'] == checksum, f'Signoff identity changed: {name}')
        check(files[f'release-inputs/{name}'] == checksum, f'Custom action input changed: {name}')
    top = 'tt_um_janestreet_wave_engine'
    check(release['precheck_gds_sha256'] == files[f'signoff/artifacts/{top}.gds'], 'Precheck GDS identity changed')
    check(release['archived_synthesis_gate_sha256'] == files['replay/reference/post-synthesis.v'], 'Synthesis netlist changed')
    reports = evidence / 'checks'
    rtl = cases([reports / 'rtl.xml'], 8)
    for stage in ('post-synth', 'post-route'):
        check(cases(sorted((reports / stage).glob('*.xml')), 8) == rtl, f'{stage} case mismatch')
    check(cases([bundle / 'replay/demo/rtl-results.xml'], 8) == rtl, 'Clean replay case mismatch')

    demo = bundle / 'replay/demo'
    check(digest(demo / 'manifest.json') == digest(reports / 'demo-manifest.json'), 'Demo manifest changed')
    images = json.loads((demo / 'manifest.json').read_text())
    check(len(images) == 18, 'Expected 18 demo images')
    for image in images:
        for name, checksum in image['sha256'].items():
            check(digest(demo / name) == checksum, f'Demo content changed: {name}')

    for path in (reports / 'formal.log', bundle / 'replay/formal.log'):
        verdicts = set(path.read_text().splitlines())
        check({'engine: induction passed', 'loader: induction passed', 'store: induction passed',
               'engine-fault: expected counterexample'} <= verdicts, f'Incomplete proofs: {path}')
    precheck = cases([reports / 'precheck.xml'], 10)
    check(precheck['KLayout SG13CMOS5L DRC'] == 1, 'Missing full DRC')
    for path in sorted((reports / 'drc').glob('*.xml')):
        items = ET.parse(path).getroot().find('items')
        check(items is not None and len(items) == 0, f'DRC markers or missing report: {path}')
    check(len(list((reports / 'drc').glob('*.xml'))) == 3, 'Expected three DRC reports')

    lvs = json.loads((reports / 'lvs-state.json').read_text())['metrics']
    lvs_metrics = [value for key, value in lvs.items() if key.startswith('design__lvs_')]
    check(len(lvs_metrics) == 7 and not any(lvs_metrics) and not lvs['magic__illegal_overlap__count'], 'LVS errors')
    strict = json.loads((reports / 'strict-lvs.json').read_text())
    check(strict and all(not p.get('badnets') and not p.get('badelements') for p in strict), 'Strict LVS mismatch')
    check('Final result: Circuits match uniquely.' in (reports / 'strict-lvs.rpt').read_text(), 'Missing strict LVS verdict')
    timing = json.loads((reports / 'timing-state.json').read_text())['metrics']
    for key in ('design__max_slew_violation__count', 'design__max_cap_violation__count',
                'design__max_fanout_violation__count', 'route__drc_errors', 'antenna__violating__nets',
                'antenna__violating__pins', 'design__power_grid_violation__count'):
        check(timing[key] == 0, key)
    for metric in ('timing__setup__ws', 'timing__hold__ws'):
        corners = [value for key, value in timing.items() if key.startswith(metric + '__corner:')]
        check(len(corners) == 3 and min(corners) >= 0, metric)
    grid = ' '.join((reports / 'power-grid.log').read_text().split())
    check(all(f'All shapes on net {net} are connected.' in grid for net in ('VPWR', 'VGND')), 'Grid disconnected')
    replay = json.loads((bundle / 'replay/physical-replay.json').read_text())
    expected_views = {'eco-preparation': 5, 'detailed-routing': 4, 'post-filler': 2}
    check({stage['stage']: len(stage['files']) for stage in replay['physical_views']} == expected_views,
          'Physical replay view inventory changed')
    for stage in replay['physical_views']:
        check(all(view['original_sha256'] == view['replay_sha256'] for view in stage['files'].values()),
              f"Physical replay changed: {stage['stage']}")
    check(replay['original_timing'] == replay['replay_timing'], 'Physical replay metrics changed')
    print(f'PASS: {len(files)} hashed files, 24 archived tests, 8 fresh replay tests, 18 images, proofs, and physical signoff')


if __name__ == '__main__':
    main()
