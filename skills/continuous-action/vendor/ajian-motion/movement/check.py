"""Measure a finished clip against the floor and against gravity, and name the times to watch.

The feet are the only support counted. A seat, a table or a hand on a wall is not known here, so a clip that rests
on one reads as out of balance from the moment the weight leaves the feet.
"""
import json
from pathlib import Path
import numpy as np
from scipy.ndimage import median_filter
from scipy.signal import savgol_filter
from scipy.spatial import ConvexHull, QhullError
from scipy.spatial.transform import Rotation
from . import rig as g
from .support import mass_estimate

G = 9.81
# A resting sole point stays within 4 mm of the level it stands on in every bundled clip. Swing passes higher.
TOUCH = .004
# Each limit is where a line of the report starts to name a time.
SLIDE = .01    # m a sole point travels along the floor during one plant
DIP = .01      # m a sole point sinks below the level the feet stand on
POP = .01      # m a joint sits from the path its four neighbouring frames trace
ALONE = 4.     # times the same measure over the quarter second around it, so a fast smooth swing is not a pop
FOLD = 120.    # degrees a digit joint turns from its straight rest pose. A finger folds about 100
PALM_TURN = 20.  # degrees, screen for a swinging palm with stationary digit bases
FOLLOW_RATIO = .30
FALL = 1.3     # g. Only gravity pulls the mass centre down, so more than 1 needs a pull from below
LOAD = 5.      # body weights on the feet. Sprinting peaks near 4
GRIP = 1.      # friction the feet need. Rubber on a dry floor holds about 1
LEAN = .05     # m the pressure point may leave the sole points: half a foot's width
SPAN = .1      # s over which forces are read, and the least time out of balance that counts
STILL = .3     # s without a change of contact, before and after, for the body to count as standing
SOLES = ('leftFoot heel', 'leftFoot ball', 'leftFoot toe', 'rightFoot heel', 'rightFoot ball', 'rightFoot toe')


def soles(p, D):
    # The heel and ball of rig.sole, and the tip of the toes, where a push-off ends.
    out = []
    for w in (71, 85):
        tip = p[w+1]+g.mv(D[w+1], np.array([0, -g.T[w+1, 1]+.002, .06]))
        out.append(np.concatenate([g.sole(p, D, w), tip[:, None]], 1))
    return np.concatenate(out, 1)


def tips(p, D):
    # The end sites of the BVH export, so a turn of the head or of a fingertip shows as travel too.
    names, out = [], []
    for j in g.ids:
        names.append(g.labels[j])
        out.append(p[j])
        if not any(g.par[i] == j for i in g.ids):
            tip = [0, .14, 0] if j == 5 else [0, 0, .06] if j in (72, 86) else g.unit(g.vec(j))*.017
            names.append(g.labels[j])
            out.append(p[j]+g.mv(D[j], np.array(tip, float)))
    return names, np.stack(out, 1)


def runs(mask):
    edge = np.flatnonzero(np.diff(np.r_[0, mask.astype(int), 0]))
    return list(zip(edge[::2], edge[1::2]))


def outside(point, corners):
    # Distance from a point to the convex outline of the corners, zero inside it.
    corners = np.unique(np.round(corners, 6), axis=0)
    if len(corners) > 2:
        try:
            corners = corners[ConvexHull(corners).vertices]
        except QhullError:
            corners = corners[np.argsort(corners@np.linalg.svd(corners-corners.mean(0))[2][0])[[0, -1]]]
    if len(corners) > 2:
        a, b = corners, np.roll(corners, -1, 0)
        side = (b-a)[:, 0]*(point-a)[:, 1]-(b-a)[:, 1]*(point-a)[:, 0]
        if (side >= 0).all() or (side <= 0).all():
            return 0.
    else:
        a, b = corners[:1], corners[-1:]
    along = np.clip(((point-a)*(b-a)).sum(1)/np.maximum(((b-a)**2).sum(1), 1e-12), 0, 1)
    return float(np.linalg.norm(a+along[:, None]*(b-a)-point, axis=1).min())


def hand_follow(D, n, dt):
    """Return the most pronounced suspect interval on either hand.

    Compare world orientations over several durations. A single pointing
    finger or a purposeful curl should not trigger a whole-hand warning.
    """
    def turn(rot, k):
        delta = g.tr(rot[:-k]) @ rot[k:]
        return np.degrees(np.arccos(np.clip((np.trace(delta, axis1=-2, axis2=-1)-1)*.5, -1, 1)))
    steps = sorted({max(1, round(s/dt)) for s in (.12, .24, .36, .60, .90)})
    for hand in (9, 35):
        bases = np.stack([D[hand+i] for i in (1, 4, 7, 10, 13)], axis=1)
        worst = None
        for k in steps:
            if k >= n:
                continue
            palm = turn(D[hand], k)
            digits = np.median(turn(bases, k), axis=1)
            bad = (palm >= PALM_TURN) & (digits <= palm*FOLLOW_RATIO)
            if not bad.any():
                continue
            i = int(np.argmax(np.where(bad, palm-digits, -1)))
            hit = (float(palm[i]-digits[i]), i, i+k, float(palm[i]), float(digits[i]))
            if worst is None or hit[0] > worst[0]:
                worst = hit
        if worst:
            yield g.labels[hand], worst


def measure(track):
    x = np.asarray(track['poses'], float)
    if x.ndim != 2 or x.shape[1] != 207 or len(x) < 9 or not np.isfinite(x).all():
        raise ValueError('Expected nine or more finite 207-value rows')
    n, sec = len(x), float(track['duration'])
    if not np.isfinite(sec) or sec <= 0:
        raise ValueError('Expected a finite positive duration')
    dt = sec/(n-1)
    if not 0 < dt or not np.isfinite(1/dt):
        raise ValueError('Invalid frame duration')
    at = lambda i: round(float(i)*dt, 3)
    p, D = g.unpack(x[:, :3], x[:, 3:])
    sole = soles(p, D)
    h = sole[..., 1]
    # The toe tips pass a few millimetres under the others at push-off, so the level is read from heel and ball.
    level = float(np.percentile(h[:, [0, 1, 3, 4]].min(1), 5))
    down = h < level+TOUCH
    grounded = down.any(1)
    change = np.zeros(n, bool)
    change[1:] = (down[1:] != down[:-1]).any(1)
    out = dict(seconds=sec, frames=n, fps=round(1/dt, 2), level=level, found=[])

    def note(kind, when, value, text, **more):
        out['found'].append(dict(kind=kind, at=when, value=round(float(value), 4), text=text, **more))

    # Floor. A planted heel or ball should neither travel nor sink. The toe tips only widen the support.
    firm = (0, 1, 3, 4)
    travel = np.r_[np.linalg.norm(np.diff(sole[..., [0, 2]], axis=0), axis=-1), np.zeros((1, 6))]
    plants = [(float(travel[a:b-1, k].sum()), k, a, b) for k in firm for a, b in runs(down[:, k])]
    out['plants'] = len(plants)
    out['slide'] = max([s for s, *_ in plants], default=0.)
    for s, k, a, b in sorted(plants, reverse=True):
        if s >= SLIDE:
            peak = a+int(np.argmax(travel[a:b-1, k]))
            note('slide', at(peak), s, '%s travels %.1f cm along the floor while down from %.2f to %.2f s'
                 % (SOLES[k], s*100, a*dt, (b-1)*dt), part=SOLES[k], span=[at(a), at(b-1)])
    out['dip'] = max(0., level-float(h[:, firm].min()))
    if out['dip'] >= DIP:
        i, k = np.unravel_index(np.argmin(h[:, firm]), (n, 4))
        k = firm[k]
        note('dip', at(i), out['dip'], '%s sinks %.1f cm below the level the feet stand on' % (SOLES[k], out['dip']*100),
             part=SOLES[k])

    # Pops. How far a frame sits from the cubic through the two frames before it and the two after.
    # A landing or a push-off bends a leg's path for real, so legs are left out for a twentieth of a second around a
    # change of contact that lasts. A foot that leaves the floor for a frame or two is a pop like any other.
    names, q = tips(p, D)
    off = np.zeros(q.shape[:2])
    off[2:-2] = np.linalg.norm(-q[:-4]+4*q[1:-3]-6*q[2:-2]+4*q[3:-1]-q[4:], axis=-1)/6
    usual = median_filter(off, size=(2*min((n-1)//2,round(.125/dt))+1, 1), mode='nearest')
    lasting = median_filter(down.astype(int), size=(5, 1), mode='nearest')
    landing = np.r_[np.zeros((1, 6), bool), lasting[1:] != lasting[:-1]]
    for side, points in (('left', landing[:, :3]), ('right', landing[:, 3:])):
        radius = min((n-1)//2, max(2, round(.05/dt)))
        near = np.convolve(points.any(1), np.ones(2*radius+1), 'same') > 0
        leg = np.array([name.startswith(side) and name[len(side):] in ('UpperLeg', 'LowerLeg', 'Foot', 'Toes') for name in names])
        off[np.ix_(near, leg)] = 0
    alone = np.where(off >= ALONE*usual, off, 0)
    out['pop'] = float(alone.max())
    for a, b in runs(alone.max(1) >= POP):
        i = a+int(np.argmax(alone[a:b].max(1)))
        j = int(np.argmax(alone[i]))
        note('pop', at(i), off[i, j], '%s sits %.1f cm from the path its neighbouring frames trace' % (names[j], off[i, j]*100),
             part=names[j])

    # Digits. Nothing folds a finger much past a right angle, so more means it was left behind by the hand.
    digit = [i for i, j in enumerate(g.ids) if any(w in g.labels[j] for w in ('Index', 'Middle', 'Ring', 'Little', 'Thumb'))]
    fold = np.degrees(Rotation.from_quat(x[:, 3:].reshape(n, 51, 4)[:, digit].reshape(-1, 4)).magnitude()).reshape(n, -1)
    out['fold'] = float(fold.max())
    if out['fold'] >= FOLD:
        i, k = np.unravel_index(np.argmax(fold), fold.shape)
        note('fingers', at(i), fold[i, k], '%s turns %.0f degrees from its rest pose' % (g.labels[g.ids[digit[k]]], fold[i, k]),
             part=g.labels[g.ids[digit[k]]])

    for hand, (gap, a, b, palm, digits) in hand_follow(D, n, dt):
        note('follow', at(b), gap, '%s turns %.1f degrees but its finger bases turn only %.1f (median) from %.2f to %.2f s'
             % (hand, palm, digits, a*dt, b*dt), part=hand, span=[at(a), at(b)],
             palm=round(palm, 3), digits=round(digits, 3))

    # Gravity. The mass centre obeys the push of the floor and the pull of the earth, whatever the limbs do.
    w = min(n if n % 2 else n-1, max(5, 2*round(SPAN/2/dt)+1))
    centre = mass_estimate(p, D)
    smooth = savgol_filter(centre, w, 3, axis=0)
    acc = savgol_filter(centre, w, 3, deriv=2, delta=dt, axis=0)
    inner = np.zeros(n, bool)
    inner[w//2:n-w//2] = True
    drop = np.where(inner, -acc[:, 1]/G, 0)
    lift = 1-drop
    out['fall'] = float(drop.max())
    for a, b in runs(drop >= FALL):
        i = a+int(np.argmax(drop[a:b]))
        note('fall', at(i), drop[i], 'the mass centre is pulled down at %.1f g' % drop[i])
    air = [(a, b) for a, b in runs(~grounded) if b-a >= 5 and a > 0 and b < n]
    out['flights'] = len(air)
    if air:
        t = np.arange(n)*dt
        out['flight'] = float(np.mean([-2*np.polyfit(t[a:b]-t[a], centre[a:b, 1], 2)[0]/G for a, b in air]))
    held = grounded & inner
    out['load'] = float(lift[held].max()) if held.any() else 0.
    for a, b in runs(held & (lift >= LOAD)):
        i = a+int(np.argmax(lift[a:b]))
        note('load', at(i), lift[i], 'the feet carry %.1f body weights' % lift[i])
    # Read over a tenth of a second, a short stance mixes with the flight beside it at its ends, so sideways forces
    # are judged only while the feet carry most of the body's weight.
    held &= lift >= .8
    grip = np.where(held, np.linalg.norm(acc[:, [0, 2]], axis=1)/G/np.maximum(lift, .8), 0)
    out['grip'] = float(grip.max())
    for a, b in runs(grip >= GRIP):
        i = a+int(np.argmax(grip[a:b]))
        note('grip', at(i), grip[i], 'the feet need a friction of %.1f to push this hard sideways' % grip[i])
    # The point the floor pushes through, from the mass centre alone. Turning momentum is left out.
    # A step is a fall caught in time, and how far the weight may run ahead of the feet in one is not judged here.
    size = 2*round(STILL/dt)+1
    standing = held & (np.convolve(change, np.ones(size), 'same') == 0) if size <= n else np.zeros(n, bool)
    press = smooth[:, [0, 2]]-smooth[:, 1:2]*acc[:, [0, 2]]/(G*np.maximum(lift, .8))[:, None]
    lean = np.array([outside(press[i], sole[i, down[i]][:, [0, 2]]) if standing[i] else 0. for i in range(n)])
    out['stood'] = round(float(standing.sum()*dt), 3)
    out['lean'] = float(lean.max())
    for a, b in runs(lean >= LEAN):
        if (b-a)*dt >= SPAN:
            i = a+int(np.argmax(lean[a:b]))
            note('balance', at(i), lean[i], 'the weight presses %.0f cm outside the feet from %.2f to %.2f s'
                 % (lean[i]*100, a*dt, (b-1)*dt), span=[at(a), at(b-1)])
    for key, value in out.items():
        if isinstance(value, float):
            out[key] = round(value, 4)
    out['found'].sort(key=lambda e: e['at'])
    if track.get('props'):
        out['props'] = sorted(track['props'])
    return out


def report(name, m):
    worst = {}
    for e in m['found']:
        if e['kind'] not in worst or e['value'] > worst[e['kind']]['value']:
            worst[e['kind']] = e

    def line(kind, quiet):
        e = worst.get(kind)
        if not e:
            return '%-8s %s' % (kind, quiet)
        more = sum(f['kind'] == kind for f in m['found'])-1
        return '%-8s %s | at %.2f s%s' % (kind, e['text'], e['at'], ' | %d more' % more if more else '')

    flights = ' | %d flights fall at %.2f g on average' % (m['flights'], m['flight']) if 'flight' in m else ''
    rows = ['%s | %.2f s | %d frames at %g fps' % (name, m['seconds'], m['frames'], m['fps']),
            line('slide', 'no heel or ball travels over %.1f cm while down (%d plants, most %.1f cm)'
                 % (SLIDE*100, m['plants'], m['slide']*100)),
            line('pop', 'every joint keeps to the path its neighbouring frames trace (most %.1f cm off)' % (m['pop']*100)),
            line('fingers', 'no digit turns over %d degrees from rest (most %.0f)' % (FOLD, m['fold'])),
            line('fall', 'the mass centre drops at %.1f g at most' % max(m['fall'], 0))+flights+' (free fall is 1 g)',
            line('load', 'the feet carry %.1f body weights at most' % m['load']),
            line('grip', 'the feet need a friction of %.1f at most' % m['grip']),
            line('balance', 'the weight stays over the feet through %.1f s of standing (%.0f cm outside at most)'
                 % (m['stood'], m['lean']*100) if m['stood'] else 'not judged, the footing never stays the same for %.1f s' % (2*STILL))]
    if 'follow' in worst:
        rows.insert(4, line('follow', ''))
    if 'dip' in worst:
        rows.insert(2, line('dip', ''))
    if abs(m['level']) >= DIP:
        rows.append('level    the feet stand %.1f cm %s y = 0' % (abs(m['level'])*100, 'above' if m['level'] > 0 else 'below'))
    if 'props' in m:
        rows.append('props    %s | only the floor is counted as support' % ', '.join(m['props']))
    times = sorted({(e['at'], e['kind']) for e in worst.values()})
    rows.append('watch    '+(' | '.join('%.2f s %s' % t for t in times) if times else 'nothing over the limits'))
    return '\n'.join(rows)


def check(path):
    m = measure(json.loads(Path(path).read_text('utf8')))
    return m, report(Path(path).name, m)
