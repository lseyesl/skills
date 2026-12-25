"""Layered, folded hair constructed from head and ear landmarks."""
from math import sin, cos, pi, tau
import numpy as np
from wardrobe import oval


def coiffure(kit, *, bun_size=1., locks=12, length=.56, lock_offset=0.):
    if not 6 <= locks <= 48 or not .4 <= bun_size <= 2 or not .32 <= length <= 1.2 or not 0 <= lock_offset <= .09:
        raise ValueError("Hair parameters outside supported range")
    fit = kit.fit
    top = fit.anchor("head_top")[2]
    scalp = fit.surface("scalp")
    eye = fit.anchor("left_eye")[2]
    center = (scalp[:, 1].min()+scalp[:, 1].max())/2
    radius = max(abs(fit.anchor("left_ear")[0]), abs(fit.anchor("right_ear")[0]))
    scale = radius / .081
    sx = .111*scale
    sy = np.ptp(scalp[:, 1])*.62
    h = top-eye
    def point(x, y, z):
        return (x*scale, center+y*scale, eye+z*h/.10)
    def lock(name, path, widths, material="hair", depth=.35, axis=(0,-1,0)):
        return kit.sweep("Hair", name, [point(*p) for p in path],
                         [w*scale for w in widths], material, "head", depth, axis)
    rows = []
    for f in (0, .23, .5, .74, .9, .985):
        ring = []
        for j in range(40):
            t = tau*j/40
            start = .47 + 1.70*max(0, cos(t))**2
            angle = start + f*(pi-start)
            ring.append((sx*sin(t)*sin(angle), center-sy*cos(t)*sin(angle),
                         eye-h*.99*cos(angle)+.028*scale))
        rows.append(ring)
    kit.loft("Hair", "Hairline cap", rows, "hair", "head")
    # Overlapping curved paper locks, grouped into three uneven tails.
    for i in range(locks):
        u = (2*i+1)/locks-1
        x = u*.084
        curl = .037*sin(4*u+.7)
        end = -length*(1-.24*abs(u)+.075*sin(i*2.3))
        lock("Folded fall", [(x*.64,.066,.063),(x,.114,.01),
                             (x*1.12-.012,.209,-.116),
                             (x*1.23-.027,.254-.016*u*u,-.215),
                             (x*1.32-.021,.262-.029*u*u,end*.69),
                             (x*1.38+.017+curl*.4,.244+.012*sin(i),end*.87),
                             (x*1.23+.013+curl,.218,end)],
             [.012,.022,.019,.024,.021,.012,.0006], "lock" if i%3==1 else "hair", .44)
    for sign in (-1,1):
        for i in range(3):
            k = i*.020
            lock("Temple fan",[(sign*(.001-k*.08),-.121+i*.004,.057+k*.69),
                               (sign*(.048+k*.46),-.114+i*.006,.076+k*.46),
                               (sign*(.082+k*.35),-.082,.038+k*.9),
                               (sign*(.107+k*.20),-.039,-.002+k),
                               (sign*.098,.042,-.032+k), (sign*.042,.094,-.046+k)],
                 [.003,.028,.027,.025,.019,.002], "lock" if i==1 else "hair",.44)
        lock("Cheek lock",[(sign*.074,-.084,.060),(sign*.089,-.073,.014),
                           (sign*.086,-.077,-.058),(sign*.096,-.099-lock_offset*.55,-.142),
                           (sign*.121,-.128-lock_offset,-.219),(sign*.126,-.135-lock_offset,-.266),
                           (sign*.11,-.146-lock_offset,-.319)],
             [.013,.017,.014,.017,.012,.007,.0007],"hair",.40)
    # Wind broad folded strips around a smaller core in the frontal plane.
    bz = eye+.139*h/.10
    kit.loft("Hair", "High knot", [oval(bz+z*scale*bun_size, x*scale*bun_size,
             y*scale*bun_size,center+.02*scale,24,.002*scale)
             for z,x,y in [(-.081,.043,.044),(-.046,.116,.086),(.024,.116,.076),
                           (.069,.066,.061),(.078,.001,.001)]],"hair","head")
    for j in range(6):
        layers = []
        for u in np.linspace(0, 1, 14):
            angle = j*tau/6 + .18 + 1.56*u
            r = (.12+.82*sin(2.12*u)**.84)*bun_size
            row = []
            for v in (-1, -.33, .55, 1):
                a = angle + v*(.46+.18*u)
                arc = r*(1+.068*v)
                row.append(point(.132*arc*cos(a),
                                 .01-bun_size*(.103-.137*u**4+.016*v+.011*(1-abs(v))),
                                 .143+.094*arc*sin(a)))
            layers.append(row)
        kit.loft("Hair", "Spiral knot", layers, "hair" if j%3 else "lock", "head", False, .0018)
    # Layered chignon at the nape covers the rear core of the knot.
    for j in range(3):
        a = .015*j
        lock("Nape wrap", [(-.102,.050,.088+a),(-.082,.097,.074+a),
             (-.043,.12,.064+a),(.036,.121,.078+a),(.085,.094,.112+a),
             (.105,.048,.139+a)], [.003,.018,.023,.025,.017,.003],
             "lock" if j==1 else "hair", .5, (0,1,0))
    return point
