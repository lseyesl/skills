"""Parametric crossover jacket, concertina skirt and flared sleeves."""
from math import cos, sin, pi, tau
import numpy as np
from wardrobe import oval, blend


def fitted_ring(kit, height, clearance):
    """Sample the convex torso envelope plus a normal allowance, in angular order."""
    points = kit.fit.section(height)[:, :2]
    centre = np.array([0., (points[:, 1].min()+points[:, 1].max())*.5])
    angles = np.arange(96)*tau/96
    normals = np.column_stack((np.sin(angles), -np.cos(angles)))
    support = ((points-centre) @ normals.T).max(axis=0) + clearance*kit.s
    # Elliptical guide rays spread the samples evenly across a shallow chest.
    rays = normals[::2]*np.ptp(points, axis=0)
    radius = np.min(support / np.maximum(rays @ normals.T, 1e-9), axis=1)
    return [(x, y, height) for x, y in centre+rays*radius[:, None]]


def bodice(kit, waist, chest, neck, top, ease):
    """Two panels sharing the shoulder line and side seams, with 24-point armholes."""
    from mathutils.bvhtree import BVHTree

    s = kit.s
    z, w, d, cy = waist
    h, _, cd, _ = chest
    n, nw, nd, ny = neck
    torso = kit.skin_weights(("spine_2", "spine_3"))
    shoulder = abs(kit.anchors("left_arm")[0])
    cap = top + .087*s
    pit = top - .124*s
    # Thick torsos shift the chest centre towards the front of the body.
    # Give the rear armhole enough room without inflating a narrow sleeve.
    rear_ease = max(0., cd - .114*s)
    v = top + .004*s
    rim = nw + .009*s
    high = max(n+.012*s, cap+.016*s)
    skin = kit.fit.surface("skin_exterior")
    skin = skin[(skin[:, 2] > h-.025*s) & (skin[:, 2] < high)]
    verts, faces, lookup = [], [], {}

    def index(p):
        key = tuple(round(float(x), 7) for x in p)
        if key not in lookup:
            lookup[key] = len(verts)
            verts.append(p)
        return lookup[key]

    levels = [z-.016*s, z, z+.024*s, z+.048*s, (z+.048*s+h)/2, h, (h+pit)/2, pit]
    rings = [fitted_ring(kit, level, ease) for level in levels]
    # Ease into the armhole along the flanks only, keeping the centre front fitted.
    for i, extra in ((-2, .005), (-1, .014)):
        rings[i] = [(x + np.sign(x)*extra*s*abs(sin(j*pi/24))**4, y, height)
                    for j, (x, y, height) in enumerate(rings[i])]
    panels = {}
    for sign in (-1, 1):
        indices = [j % 48 if sign < 0 else 24-j for j in range(-12, 13)]
        rows = [[ring[j] for j in indices] for ring in rings]
        pit_row = rows[-1]
        for k in range(1, 13):
            t = k*pi/12
            f = (1-cos(t))/2
            row = []
            for j in range(-12, 13):
                u = min(abs(j)/4, 1.)
                outer = max(0., (abs(j)-4)/8)
                # Top edge travels from the centre of the neckline to the sleeve head.
                end_x = rim*u + (shoulder-rim)*outer
                start_x, y0, _ = pit_row[j+12]
                x = (1-f)*start_x + f*np.sign(j)*end_x
                end_z = (v+(high-v)*u if sign < 0 else high) - (high-cap)*outer
                end_y = ny + sign*nd*(1-u**3) + outer*(.008*s-ny)
                height = pit+(end_z-pit)*f
                y = (1-f)*y0 + f*end_y + sign*s*(.011*sin(t)**2 + .086*sin(t)*outer**7)
                if sign > 0:
                    y += rear_ease*outer**5*sin(t)
                # Keep the fabric clear of the shoulder blades and clavicles.
                local = skin[(abs(skin[:, 0]-x)<.012*s) & (abs(skin[:, 2]-height)<.012*s)]
                neckline = k == 12 and sign < 0 and abs(j) < 4
                if len(local) and (0 < k < 12 or neckline) and abs(j) < 12:
                    y = sign*max(sign*y, (sign*local[:, 1]).max() + ease*s*.8)
                row.append((x, y, height))
            rows.append(row)
        # Spread local clearance corrections over neighbouring rows.
        for _ in range(3):
            for k in range(len(rings)-2, len(rows)-1):
                for j in range(1, 24):
                    x, y, height = rows[k][j]
                    prev, nxt = rows[k-1][j], rows[k+1][j]
                    factor = (height-prev[2])/(nxt[2]-prev[2])
                    depth = (1-factor)*prev[1] + factor*nxt[1]
                    across = (rows[k][j-1][1]+rows[k][j+1][1])*.5
                    rows[k][j] = (x, sign*max(sign*y, sign*depth, sign*across), height)
        panels[sign] = rows
        for lower, upper in zip(rows, rows[1:]):
            for i in range(24):
                face = tuple(map(index, (lower[i], lower[i+1], upper[i+1], upper[i])))
                faces.append(face if sign < 0 else face[::-1])
    jacket = kit.mesh("Jacket", "Wrap", verts, faces, "silk",
             [torso(0, p) for p in verts], .0014)
    for poly in jacket.data.polygons:
        poly.use_smooth = True
    surface = BVHTree.FromPolygons(verts, faces)

    def front(x, height, fallback):
        hit = surface.ray_cast((x, -s, height), (0, 1, 0))[0]
        return hit.y if hit is not None and hit.y < 0 else fallback

    # Continue the V opening down the front. Trim the inner band at the
    # centreline of the outer one so its end stays hidden as the torso bends.
    span = .88*w
    rise = v - (z + .043*s)
    band_width, band_drop = .046*s, .041*s
    slope = span/rise
    for side in (-1, 1):
        band = []
        steps = 24 if side == 1 else 6
        for i in range(-4, steps+1):
            strip = []
            for u in (0, .09, .14, .51, .94, 1):
                if i <= 0:
                    x, y, height = panels[-1][-1][12-side*i]
                else:
                    travel = span
                    if side < 0:
                        travel = ((band_width + band_drop*slope)*.5
                                  + u*(band_width-band_drop*slope))*.5
                    x = -side*travel*i/steps
                    height = v - travel*i/(steps*slope)
                    y = cy-d
                xx = x + side*u*band_width
                zz = height - u*band_drop
                depth = front(xx, zz, y) if u or i > 0 else y
                fold = .002 if u == .09 else 0.
                gap = (.002 + .004*(side == 1) + .002*sin(pi*u) + fold)*s
                strip.append((xx, depth-gap, zz))
            band.append(strip[::-side])
        kit.loft("Jacket", "Crossed lapel", band, "ivory", torso, False, .002)
    holes = {}
    for side in (-1, 1):
        j = 12+side*12
        holes[side] = [r[j] for r in panels[1][-13:][::-1]] + [r[j] for r in panels[-1][-12:-1]]
    return holes, torso, jacket


def dress(kit, *, pleats=28, hem=.49, ease=.014, bodice_ease=.008, drop=.505, opening=.068):
    if not 8 <= pleats <= 96 or min(hem, ease, drop, opening) <= 0:
        raise ValueError("Check pleats and garment dimensions")
    if not .005 <= bodice_ease <= .025:
        raise ValueError("Bodice allowance must be 5–25 mm at standard height")
    s, a, levels = kit.s, kit.anchors, kit.fit.levels
    z = levels["waist"]
    def waist_profile(level):
        ring = np.asarray(fitted_ring(kit, level, bodice_ease))
        return level, max(abs(ring[:, 0])), np.ptp(ring[:, 1])/2, (ring[:, 1].max()+ring[:, 1].min())/2
    _, w, d, cy = waist_profile(z)
    lower = kit.profile(z-.052*s, .007)
    skirt_waist = kit.profile(z, .006)
    hip, hw, hd, hy = kit.profile("hips", ease+.015)
    neck, nw, nd, ny = kit.profile("neck", ease)
    h = levels["chest"]
    top = a("left_arm")[2]
    bottom = kit.fit.bottom - .017*s
    hem *= s
    if hem < hw or d <= 0:
        raise ValueError("Hem must allow the fitted hip circumference")
    kit.controls({"Drape": ("hips", (0, cy, z), (0, cy, hip-.27*s)),
                  "Hem": ("Drape", (0, cy, hip-.27*s), (0, cy, bottom))})
    def skirt_bind(i, p):
        return blend("Drape", "Hem", (hip-.10*s-p[2])/(.42*s))
    profiles = [(bottom, hem, .77*hem, 0, .038*s),
                (bottom+.18*s, hem*.81, .66*hem, 0, .034*s),
                (hip-.48*s, hw+.109*s, hd+.125*s, hy, .023*s),
                (hip-.23*s, hw+.06*s, hd+.062*s, hy, .015*s),
                (hip, hw, hd, hy, .012*s), (*lower, .004*s), (*skirt_waist, .001*s)]
    pleat_rows = []
    for level, row in enumerate(profiles):
        points = []
        for j, (x, y, height) in enumerate(oval(*row[:4], pleats*2, row[4])):
            phase = j*pi/pleats
            weight = max(0., 1-level/4)
            spread = 1 + weight*(.018*sin(5*phase)+.013*sin(9*phase))
            if not level:
                height += s*(.007+.009*sin(7*phase)+.015*(j%2))
            points.append((x*spread, y*spread, height))
        pleat_rows.append(points)
    kit.loft("Skirt", "Knife pleats", pleat_rows, "ivory", skirt_bind)
    def skirt_point(t, height, offset):
        rx, ry, y, fold = [np.interp(height, [p[0] for p in profiles], [p[k] for p in profiles])
                           for k in range(1, 5)]
        # Compress the overlapping skirt panels where they tuck into the sash.
        tuck = np.clip((z-height-.046*s)/(.055*s), .08, 1.)
        r = fold + offset*s*tuck
        return (sin(t)*(rx+r), y-cos(t)*(ry+r), height)
    for side in (-1, 1):
        for layer in range(2):
            rows = []
            for f in (0, None, .28, .55, .8, 1):
                row = []
                for j in range(13):
                    u = j/12
                    end = (hip-(.014+.36*u)*s if layer else bottom+(.21-.15*u+.046*sin(2*pi*u))*s)
                    # Keep a dedicated row of flattened folds inside the belt hem.
                    fraction = .052*s/(z-end) if f is None else f
                    t = side*(.11+u*1.66 + fraction*(.32-layer*.26))
                    row.append(skirt_point(t, z + fraction*(end-z), .011+layer*.008+.011*(j%2)))
                rows.append(row)
            kit.loft("Skirt", "Folded overskirt", rows, "silk", skirt_bind, False, .0016)
    # A pointed central pleat carries the small lower sprig.
    bib = []
    for f in (0, .25, .62, 1):
        bib.append([skirt_point(t*(.11+.07*f),
                   z-.067*s + f*(bottom+(.158+.123*abs(t)+.026*t)*s-z+.067*s),
                   .008+.009*(1-abs(t))) for t in (-1., -.5, 0., .5, 1.)])
    kit.loft("Skirt", "Central fold", bib, "ivory", skirt_bind, False, .0015)
    holes, torso, jacket = bodice(kit, (z, w, d, cy), kit.profile(h, ease+.005),
                          (neck, nw, nd, ny), top, bodice_ease)
    belt_ease = bodice_ease + .014
    for i, belt_levels in enumerate(((-.053, -.026, 0, .024, .047), (-.033, -.026), (.013, .02))):
        rows = [fitted_ring(kit, z+k*s, belt_ease + (.002 if i else 0) + max(-k, 0)*.1)
                for k in belt_levels]
        if not i:
            # Let the bottom edge clear the pleated underlayer at the back too.
            rows[0] = oval(z-.053*s, lower[1]+.012*s, lower[2]+.012*s, lower[3], 48)
            rows.append(fitted_ring(kit, z+.045*s, bodice_ease+.001))
        kit.loft("Belt", "Waist wrap", rows, "jade" if not i else "edge", "spine_2")
    for side, end in ((1, .47),(-1, .62)):
        rows = []
        for t in np.linspace(0,1,15):
            rows.append([skirt_point(side*(.075+.04*t)+u, z-.012*s-t*(end+.28*u)*s, .012+.003*(j%2)+.015*max(0,1-6*t))
                         for j,u in enumerate([-.065,0,.065])])
        kit.loft("Belt","Silk ties",rows,"jade",skirt_bind,False)
    for side, tag in ((1,"left"),(-1,"right")):
        arm, elbow, wrist = [a(tag+"_"+n) for n in ("arm","elbow","hand")]
        name = tag+"_elbow"
        kit.controls({tag+"_drape": (name, wrist, wrist-[0,0,drop*s])})
        def sleeve(i, point):
            if i < 3:
                return blend("DEF."+tag+"_arm",name,[0,.035,.70][i])
            return blend(name,tag+"_drape", (wrist[2]-point[2])/(drop*s))
        # In the arm frame the cuff remains behind the thumb even during flexion.
        forearm = wrist-elbow
        axis = forearm/np.linalg.norm(forearm)
        up = np.array([-side*axis[2], 0., side*axis[0]])
        up /= np.linalg.norm(up)
        across = side*np.cross(axis, up)*-1

        def ring(p, radius, fall, fold, bias=0):
            row = []
            for j in range(24):
                t = tau*j/24
                r = s*(radius+fold*(j%2))
                hang = .5*(1-cos(t))
                # The hem turns inwards to clear the palm, then fans out below.
                pt = p + r*(up*cos(t)+across*sin(t))
                pt += axis*float(bias*s*(1-abs(sin(t))))
                pt[0] -= side*s*fall*(.044*hang+.035*sin(t)**2)
                pt[2] -= drop*s*fall*hang
                row.append(pt)
            return row
        root = holes[side]
        upper = .48*arm+.52*elbow
        end = wrist-.035*s*axis
        rows = [root, ring(upper,.068,0,.004), ring(elbow,.066,.045,.006),
                ring(elbow+.40*forearm,.072,.32,.009),
                ring(end-.038*s*axis,opening+.006,.82,.010),
                ring(end,opening,1,.008)]
        kit.loft("Sleeves", "Bell sleeve "+tag, rows, "ivory",
                 lambda i, p: torso(0, p) if i == 0 else sleeve(i, p))
        # Short cut-paper shoulder flaps and two turned, diagonal sleeve edges.
        for label, start, finish, radius, fall, level in (
                ("Cape fold ", root, upper, .078, .065, 1),
                ("Elbow fold ", rows[1], elbow, .080, .16, 2),
                ("Turnback ", rows[2], elbow+.49*forearm, .086, .48, 3)):
            tip = ring(finish, radius, fall, .005, .027)
            layers = []
            for t in (0., .6, 1.):
                bank = []
                for j in range(-9, 10):
                    u = j % 24
                    f = t*(1-.30*abs(j)/9+.22*sin(pi*abs(j)/9))
                    point = (1-f)*np.array(start[u])+f*tip[u]
                    point[1] += .006*s*sin(tau*j/24)*sin(pi*t)
                    bank.append(point)
                layers.append(bank)
            def over(i, p):
                if i == 0 and level == 1:
                    return torso(i, p)
                return sleeve(level if i else level-1, p)
            kit.loft("Sleeves", label+tag, layers, "silk", over, False, .0016)
        for i in (0, 1):
            centre = wrist - (.006+.026*i)*s*axis
            kit.loft("Sleeves", "Cuff "+tag,
                     [ring(centre-.048*s*axis,.048+.008*i,0,.0015),
                      ring(centre,.053+.008*i,0,.002)],
                     "ivory" if i else "silk", name, thick=.0016)
    return dict(jacket=jacket, waist=(z,w+.014*s,d+.014*s,cy),skirt_point=skirt_point,skirt_bind=skirt_bind)
