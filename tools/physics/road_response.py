# SPDX-License-Identifier: GPL-3.0-only
"""Compare the two Godot road profiles on identical native fixtures."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess

from geo.world_mesh import Mesh, encode
from tools.physics.motorcycle_dynamics import ROOT, fixture, qualification, read_trace, sample, summarize


def bumps():
    vertices, triangles = [], []
    for i in range(-20, 601):
        z = i * .1
        height = sum(h * .5 * (1 + math.cos(math.pi * (z - center) / .7))
                     for center, h in [(12, .017), (18, .023), (24, .020)]
                     if abs(z - center) < .7)
        row = len(vertices)
        vertices.extend(((-5., height, z, row), (5., height, z, row + 1)))
        if row:
            triangles.extend(((row - 2, row, row - 1, 0, len(triangles)),
                              (row - 1, row, row + 1, 0, len(triangles) + 1)))
    return encode(Mesh((0., 0., 0.), tuple(vertices), tuple(triangles)))


def extra(cases):
    stats = {}
    for case in ('stop_front', 'stop_rear', 'stop_both', 'corner_brake'):
        rows = cases[case]
        corner = case == 'corner_brake'
        start = sample(rows, 2.1 if corner else 1.)
        region = [r for r in rows if start['t'] <= r['t'] <= (2.8 if corner else 9.)]
        braking = [r for r in region if r['speed'] > 2.7]
        rec = stats[case] = {
            'entry_kmh': start['speed'] * 3.6,
            'peak_slip_above_2_7_mps': [max(r['brakes'][axle][1] for r in braking) for axle in (0, 1)],
            'missing_contact_frames': sum(not all(w[0] for w in r['wheels']) for r in region),
        }
        if corner:
            rec['drop_kmh'] = (start['speed'] - region[-1]['speed']) * 3.6
        else:
            stop = next((r for r in region if r['speed'] < .1), None)
            rec['distance_m'] = math.dist(start['xz'], stop['xz']) if stop else None
            rec['time_s'] = stop['t'] - start['t'] if stop else None
            rec['held'] = max(r['speed'] for r in rows[-60:]) < .1
    rows = cases['roll_on']
    stats['roll_on'] = {str(t): sample(rows, t)['speed'] * 3.6 for t in (4, 5, 7, 9, 12)}
    rows = [r for r in cases['bumps'] if .8 <= r['t'] <= 3.]
    acc = [(r['vy'] - prev['vy']) * 60 for prev, r in zip(rows, rows[1:])]
    stats['bumps'] = {
        'rms_vertical_accel_m_s2': math.sqrt(sum(x*x for x in acc) / len(acc)),
        'peak_vertical_accel_m_s2': max(map(abs, acc)),
        'missing_contact_frames': sum(not all(w[0] for w in r['wheels']) for r in rows),
    }
    shift = cases['gears']
    first_release = next(r['t'] for r in shift if r['gear'] == 2 and not r['keys']['lever'])
    stats['keyboard'] = {
        'slalom_cross_ms': 1000 * (next(r['t'] for r in cases['slalom']
                                        if r['t'] > 2.05 and r['roll'] < 0) - 2.05),
        'second_gear_return_ms': 1000 * (next(r['t'] for r in shift if r['t'] >= first_release
                                              and r['command'][4] >= .98) - first_release),
        'pulse_throttle_kmh_at_9s': 3.6 * sample(cases['pulse_power'], 9.)['speed'],
        'pulse_release_deg_at_4s': math.degrees(sample(cases['pulse_turn'], 4.)['roll']),
    }
    return stats


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def additional_checks(new, extra_new, extra_old):
    return {
        'tap_and_hold': 0 < new['tap_100']['roll_deg'][1] < new['turn_in']['roll_deg'][1]
                        < new['hold_70']['roll_deg'][1],
        'partial_bank': new['tap_100']['roll_deg'][1] < new['pulse_turn']['roll_deg'][1]
                        < new['hold_70']['roll_deg'][1]
                        and abs(extra_new['keyboard']['pulse_release_deg_at_4s']) < 2.,
        'faster_reversal': extra_new['keyboard']['slalom_cross_ms'] < extra_old['keyboard']['slalom_cross_ms'],
        'three_supported_stops': all(extra_new[k]['held'] and extra_new[k]['distance_m'] is not None
                                     and new[k]['both_supported'] == new[k]['samples']
                                     and max(map(abs, new[k]['roll_deg'])) < 2.5
                                     for k in ('stop_front', 'stop_rear', 'stop_both')),
        'bump_response': new['bumps']['samples'] == new['bumps']['both_supported']
                         and extra_new['bumps']['rms_vertical_accel_m_s2'] < extra_old['bumps']['rms_vertical_accel_m_s2'],
        'power_modulation': extra_new['roll_on']['9'] > extra_new['roll_on']['7'] > 0.
                            and extra_new['roll_on']['12'] < extra_new['roll_on']['9']
                            and all(new[k]['both_supported'] == new[k]['samples'] for k in ('pulse_power', 'roll_on')),
    }

def run(output, godot, archive):
    baseline = json.loads((ROOT / 'data/receipts/motorcycle-dynamics-01.json').read_text())
    if sha(archive) != baseline['fixture_summary_sha256']:
        raise ValueError('Castle comparison requires the archived Road Response 01 summary')
    output.mkdir(parents=True, exist_ok=False)
    meshes = {'flat': fixture(210., -220, 220, 0.), 'slope': fixture(40., -20, 100, .16),
              'straight': fixture(80., -40, 2040, 0.), 'bumps': bumps()}
    for name, blob in meshes.items():
        (output / (name + '.brmesh')).write_bytes(blob)
    comparison = {}
    castle = json.loads(archive.read_text())['castle']
    turns = []
    for profile in ('candidate', 'response02'):
        trace = output / (profile + '.jsonl')
        with (output / (profile + '.log')).open('x') as log:
            subprocess.run([godot, '--headless', '--path', ROOT / 'game',
                            '--script', 'res://qualify_motorcycle_dynamics.gd', '--',
                            *(output / (name + '.brmesh') for name in ('flat', 'slope', 'straight')),
                            profile, trace, output / 'bumps.brmesh'], stdout=log, stderr=subprocess.STDOUT,
                           check=True, timeout=120)
        cases = read_trace(trace)
        if profile == 'candidate':
            old = read_trace(archive.with_name('candidate.jsonl'))
            comparison['legacy_identical'] = all(
                len(cases[k]) == len(old[k]) > 0 and
                all(all(current[key] == value for key, value in recorded.items())
                    for current, recorded in zip(cases[k], old[k])) for k in castle)
        turns.append(cases['tight_turn'])
        stats = summarize(cases)
        checks = qualification({'castle': castle, 'candidate': {k: stats[k] for k in castle}})
        comparison[profile] = {'checks': checks, 'extra': extra(cases), 'stats': stats}
    comparison['walking_identical'] = turns[0] == turns[1]
    comparison['additional_checks'] = additional_checks(comparison['response02']['stats'], comparison['response02']['extra'],
                                                       comparison['candidate']['extra'])
    comparison['sha256'] = {p.name: sha(p) for p in [archive, godot, ROOT / 'game/bin/libbr_extension.so',
                            ROOT / 'game/qualify_motorcycle_dynamics.gd', ROOT / 'game/ride_actuators.gd', Path(__file__),
                            *sorted(output.glob('*.brmesh')), *sorted(output.glob('*.jsonl'))]}
    (output / 'summary.json').write_text(json.dumps(comparison, indent=2, allow_nan=False) + '\n')
    failures = [p + '/' + k for p in ('candidate', 'response02')
                for k, ok in comparison[p]['checks'].items() if not ok]
    if not comparison['walking_identical']:
        failures.append('walking trace')
    if not comparison['legacy_identical']:
        failures.append('archived profile')
    failures.extend(k for k, ok in comparison['additional_checks'].items() if not ok)
    if failures:
        raise SystemExit('Failed: ' + ', '.join(failures))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--godot', type=Path, default=ROOT.parent / 'toolchain/Godot_v4.4.1-stable_linux.x86_64')
    parser.add_argument('--archive', type=Path, default=ROOT / 'output/motorcycle-dynamics-01/summary.json')
    args = parser.parse_args()
    run(args.output.resolve(), args.godot.resolve(), args.archive)
