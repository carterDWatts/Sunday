"""Personal pace suggestions from observed, explicitly run-only recordings.

This is an application heuristic, not a race prediction or a training standard.
Distances stay in metres internally; the interface uses the account's units.
"""
from datetime import date, timedelta
from math import isfinite
from statistics import median


def learn_paces(runs, reviews, attempts, today, exclude=()):
    cutoff = (date.fromisoformat(today) - timedelta(days=60)).isoformat()
    linked = {r['activity_id']: r for r in attempts
              if r.get('activity_id') and not r.get('excluded') and not r.get('skipped')}
    samples = {kind: [] for kind in ('easy', 'steady', 'hard')}
    for ident, run in runs.items():
        if ident in exclude or not cutoff <= run.get('date', '') <= today:
            continue
        review = linked.get(ident)
        if review:
            # A pending/shortened review cannot be bypassed by standalone feedback.
            if review.get('completion') != 'completed':
                continue
            intensity = review['prescription']['intensity']
            newer = reviews.get(ident, {})
            if newer.get('updated_at', 0) > review.get('updated_at', 0):
                review = newer
                intensity = review.get('intensity')
        else:
            review = reviews.get(ident, {})
            intensity = review.get('intensity')
        if intensity not in samples or not review.get('continuous') or review.get('pain'):
            continue
        seconds, metres = run.get('moving_seconds'), run.get('distance_m')
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and isfinite(v)
                   for v in (seconds, metres)) or seconds < 300 or metres < 400:
            continue
        pace = seconds / metres
        if not 180 <= pace * 1609.344 <= 1800:
            continue
        # Difficulty can ease a target; an easy rating never forces faster running.
        if intensity == 'easy':
            pace *= {1: 1.10, 2: 1.05}.get(review.get('difficulty'), 1)
        samples[intensity].append((run['date'], run.get('started_at', ''), ident, pace))
    profiles = {}
    for intensity, rows in samples.items():
        recent = sorted(rows, reverse=True)[:5]
        if not recent:
            continue
        pace = median(r[3] for r in recent)
        profiles[intensity] = {'seconds_per_m': pace, 'fast_seconds_per_m': pace * .975,
                              'slow_seconds_per_m': pace * 1.025, 'samples': len(recent),
                              'last_date': recent[0][0], 'activity_ids': [r[2] for r in recent]}
    return profiles


def apply_paces(schedule, profiles, targets=None):
    for row in schedule:
        target = (targets or {}).get(row['prescription']['intensity']) or profiles.get(row['prescription']['intensity'])
        if target:
            row['prescription']['pace_target'] = target.copy()
            if row['prescription'].get('distance_m'):
                row['prescription']['target_seconds']=row['prescription']['distance_m']*target['seconds_per_m']
    return schedule
