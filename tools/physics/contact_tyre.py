# SPDX-License-Identifier: GPL-3.0-only
"""Validate a Physics 03 Godot trace against the standing gates and tyre experiments."""
import argparse
import json
import math
from pathlib import Path
from statistics import median

from tools.physics.motorcycle_dynamics import ROOT, qualification, read_trace, sample, summarize
from tools.physics.road_response import additional_checks, extra, sha


def evaluate(trace):
    cases = read_trace(trace)
    old = ROOT / 'output/motorcycle-dynamics-01/summary.json'
    if sha(old) != json.loads((ROOT / 'data/receipts/motorcycle-dynamics-01.json').read_text())['fixture_summary_sha256']:
        raise ValueError('Unrecognized Castle reference')
    castle = json.loads(old.read_text())['castle']
    previous = json.loads((ROOT / 'data/receipts/motorcycle-dynamics-02.json').read_text())
    stats = summarize(cases)
    checks = qualification({'castle': castle, 'candidate': {k: stats[k] for k in castle}})
    metrics = extra(cases)
    checks.update(additional_checks(stats, metrics, previous['candidate']['measures']))

    def tyres(name, axle):
        return [r['tyres'][axle] for r in cases[name]]

    def coast(name):
        front = [r['tyres'][0] for r in cases[name] if .3 <= r['t'] <= .8]
        return {key: median(t[key] for t in front) for key in
                ('deflection_m', 'length_m', 'width_m', 'pressure_kpa', 'rolling_radius_m')}

    dry, soft = coast('bumps'), coast('soft_front')
    slip = cases['rear_lock']
    locked = sample(slip, 2.)['tyres'][1]
    recovered = next((r for r in slip if r['t'] > 2. and abs(r['tyres'][1]['slip_x']) < .01), None)
    low = cases['stop_low_grip']
    stop = next((r for r in low if r['t'] > 1. and r['speed'] < .1), None)
    distance = math.dist(sample(low, 1.)['xz'], stop['xz']) if stop else None
    peak = max(t['utilization'] for rows in cases.values() for r in rows for t in r['tyres'])
    loaded = sample(cases['stop_both'], 2.)['tyres']
    unloaded = sample(cases['stop_both'], 1.)['tyres']
    bank = sample(cases['hold_70'], 3.)['tyres'][0]
    metrics['tyres'] = {
        'coast_front': dry, 'soft_front': soft, 'low_grip_stop_m': distance,
        'braking_deflection_m': [t['deflection_m'] for t in loaded],
        'coasting_deflection_m': [t['deflection_m'] for t in unloaded],
        'banked_rolling_radius_m': bank['rolling_radius_m'],
        'peak_utilization': peak, 'locked_grip_factor': locked['grip_scale'],
        'recovery_s': recovered['t'] - 2. if recovered else None,
        'peak_front_disc_c': max(t['disc_c'] for t in tyres('stop_both', 0)),
        'peak_rear_tyre_c': max(t['temperature_c'] for t in tyres('rear_lock', 1)),
    }
    checks.update({
        'pressure_response': soft['pressure_kpa'] < dry['pressure_kpa']
                             and all(soft[k] > dry[k] > 0. for k in ('length_m', 'width_m', 'deflection_m')),
        'pitch_load_transfer': loaded[0]['deflection_m'] > unloaded[0]['deflection_m']
                               and loaded[1]['deflection_m'] < unloaded[1]['deflection_m'],
        'camber_radius': abs(bank['camber_rad']) > .5 and .2159 < bank['rolling_radius_m'] < dry['rolling_radius_m'],
        'combined_budget': .9 < peak <= 1.00001,
        'lock_and_recovery': locked['slip_x'] < -.95 and locked['grip_scale'] < .85
                             and recovered is not None and recovered['t'] < 2.6
                             and all(abs(r['tyres'][1]['slip_x']) < .01 for r in slip if r['t'] > 2.6),
        'grip_sensitivity': distance is not None and distance > metrics['stop_both']['distance_m']
                            and all(r['speed'] < .1 for r in low[-60:]),
        'thermal_response': locked['temperature_c'] > 20. and locked['pressure_kpa'] > 250.
                            and metrics['tyres']['peak_front_disc_c'] > 20.,
        'extra_contact': all(stats[k]['both_supported'] == stats[k]['samples']
                              for k in ('soft_front', 'stop_low_grip', 'rear_lock')),
        'walking_bank': abs(stats['tight_turn']['roll_deg'][1] - previous['response02']['peak_bank_deg']['tight_turn']) < 1.,
    })
    return {'checks': checks, 'metrics': metrics, 'stats': stats, 'trace_sha256': sha(trace)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    args = parser.parse_args()
    report = evaluate(args.trace)
    with args.trace.with_suffix('.summary.json').open('x') as out:
        json.dump(report, out, indent=2, allow_nan=False)
        out.write('\n')
    print(json.dumps(report['metrics']['tyres'], indent=2))
    failures = [k for k, ok in report['checks'].items() if not ok]
    if failures:
        raise SystemExit('Failed: ' + ', '.join(failures))
    print(len(report['checks']), 'checks passed')
