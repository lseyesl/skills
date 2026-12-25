"""Map edit frames to source instants. Timing is never visual approval."""
import argparse
import json
from fractions import Fraction
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def indexed(rows):
    require(isinstance(rows, list) and rows, 'expected nonempty list')
    result = {}
    for row in rows:
        key = row['id']
        require(isinstance(key, str) and key.strip() and key not in result, f'invalid/duplicate id {key}')
        result[key] = row
    return result


def integer(value, minimum=0):
    require(type(value) is int and value >= minimum, f'invalid frame/count: {value}')
    return value


def check(plan):
    fps = integer(plan['fps'], 1)
    events, shots = indexed(plan['events']), indexed(plan['shots'])
    coverage = {key: [] for key in events}
    frames = []
    for key, event in events.items():
        a, b = event['window']
        require(integer(a) < integer(b) and event['clip'], f'{key}: invalid source window')
        integer(event['minimum'], 1)
        for pre in event.get('after', []):
            require(pre in events and pre != key, f'{key}: invalid prerequisite {pre}')
    for shot, row in shots.items():
        start, end = row['screen']
        require(integer(start) == len(frames) and integer(end) > start, f'{shot}: gap/overlap')
        require(row['take'] and row['clip'], f'{shot}: missing take/clip')
        declared = row['events']
        require(row['take'] != 'black' or not declared, f'{shot}: black cannot show events')
        require(isinstance(declared, list) and len(set(declared)) == len(declared)
                and all(k in events and events[k]['clip'] == row['clip'] for k in declared),
                f'{shot}: unknown, duplicate or incompatible event')
        src = row['source']
        require(len(src) == end - start, f'{shot}: expected one source instant per frame')
        for i, v in enumerate(src, start):
            require(type(v) in (str, int), f'{shot}: use integer or rational source frames')
            time = Fraction(v)
            require(time >= 0, f'{shot}: negative source instant')
            keys = [k for k in declared if events[k]['window'][0] <= time < events[k]['window'][1]]
            for k in keys:
                coverage[k].append(i)
            frames.append(dict(frame=i, shot=shot, take=row['take'], clip=row['clip'],
                               source=str(time), events=keys))
    require(integer(plan['total_frames'], 1) == len(frames), 'duration mismatch')
    results, issues = {}, []
    for key, seen in coverage.items():
        event = events[key]
        longest = run = 0
        prev = -2
        for i in seen:
            run = run + 1 if i == prev + 1 and frames[i]['shot'] == frames[prev]['shot'] else 1
            longest = max(longest, run)
            prev = i
        results[key] = dict(total=len(seen), longest=longest, first=seen[0] if seen else None)
        if longest < event['minimum']:
            issues.append(f'{key}: insufficient continuous exposure')
        for pre in event.get('after', []):
            if seen and (not coverage[pre] or coverage[pre][0] >= seen[0]):
                issues.append(f'{key}: early reveal before {pre}')
    return dict(timing='revise' if issues else 'pass', visibility='pending', readability='pending',
                fps=fps, events=results, issues=issues, frames=frames)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    try:
        report = check(json.loads(parser.parse_args().plan.read_text(encoding='utf-8')))
    except (ValueError, KeyError, TypeError, OSError, ZeroDivisionError) as error:
        parser.error(str(error))
    print(json.dumps(report, ensure_ascii=False))
    raise SystemExit(int(bool(report['issues'])))
