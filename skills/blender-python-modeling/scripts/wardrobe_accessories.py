"""Folded botanical ornaments, pins, articulated drops and trailing paper streamers."""
from math import cos, sin, pi, tau
import numpy as np
from wardrobe import oval


def jewel(kit, center, size, material, bone, *, part="Jewellery", drop=False):
    x, y, z = center
    rx, ry, rz = size
    radii = [.02, .78, 1., .42, .02] if drop else [.02, .78, 1., .78, .02]
    rows = [[(px+x, py, pz) for px, py, pz in oval(z+(i-2)*rz*.5,rx*r,ry*r,y,12)]
            for i, r in enumerate(radii)]
    return kit.loft(part, "Drop" if drop else "Bead",rows,material,bone,thick=0)


def blossom(kit, center, radius, bone, material="pearl", part="Jewellery"):
    c = np.array(center)
    for j in range(5):
        t = tau*j/5
        along = np.array([sin(t),0,cos(t)])
        across = np.array([cos(t),0,-sin(t)])
        rows = []
        for length, width in ((.02,.035),(.55,.29),(.82,.295),(1,.09)):
            p = c+along*length*radius
            rows.append([p+across*radius*width*i + [0, -.08*radius*(1-abs(i)),0] for i in [-1,0,1]])
        kit.loft(part,"Petal",rows,material,bone,False,.00065)
    jewel(kit,c-[0,radius*.12,0],[radius*.22]*3,"gold",bone,part=part)


def regalia(kit, head_point, outfit, *, pendant=.14, streamers=True):
    if not .04 <= pendant <= .22 or not isinstance(streamers, bool):
        raise ValueError("Expected pendant length in metres and a boolean streamers option")
    a, s = kit.anchors, kit.s
    p = head_point
    scale = abs(p(.1,0,0)[0])*10
    kit.sweep("Jewellery","Hairpin",[p(x,-.122,.125) for x in [-.176,-.166,-.158,.15,.158,.168]],
              [r*scale for r in [.0004,.006,.0027,.0027,.006,.0004]],"gold","head",1.)
    # Two nested arcs meet at the tips of the crescent.
    rows = []
    for i in range(25):
        t = pi*i/24
        row = []
        for j in range(3):
            dx = .057*cos(t)
            dz = -(.031+.013*j)*sin(t)
            row.append(p(.05+.8*dx-.6*dz,-.135-.005*(j%2),.17+.6*dx+.8*dz))
        rows.append(row)
    kit.loft("Jewellery","Crescent",rows,"gold","head",False,.002)
    for x,z,r in [(-.054,.127,.025),(-.087,.113,.023),(-.103,.092,.016),(-.106,.136,.019),
                  (.106,.058,.014)]:
        blossom(kit,p(x,-.139,z),r*scale,"head")
    for i,x in enumerate([-.147,-.169]):
        t=.082+.021*i
        h=pendant*(1-.23*i)
        bone="Pendant."+str(i)
        kit.controls({bone:("head",p(x,-.108,t),p(x,-.108,t-h))})
        kit.sweep("Jewellery","Gilt branch",[p(-.093,-.117,.12),p(-.13,-.115,.111),p(x,-.108,t)],
                  [.0025*scale]*3,"gold","head",1.)
        kit.sweep("Jewellery","Pendant cord",[p(x,-.108,t),p(x,-.108,t-h*.8)],
                  [.0012*scale]*2,"gold",bone,1.)
        for k in range(4):
            jewel(kit,p(x,-.108,t-h*k/5),[.0038*scale]*3,"gold",bone)
        jewel(kit,p(x,-.108,t-h*.87),np.array([.011,.011,.025])*scale,"jade",bone,drop=True)
    z,w,d,cy=outfit["waist"]
    # Face-on medallion with a raised rim and a gilt crescent inlay.
    for radius, depth, material in ((.035,.009,"gold"),(.031,.014,"pearl")):
        disc = [(radius*s*cos(t),cy-d-depth*s,z+radius*s*sin(t))
                for t in np.arange(48)*tau/48]
        kit.mesh("Jewellery","Full moon",disc,[tuple(range(48))],material,"spine_2",.008)
    moon = []
    for t in np.linspace(.03, pi-.03, 21):
        moon.append([((.025*cos(t)*.65-r*sin(t)*.76)*s,cy-d-.019*s,
                      z+(.025*cos(t)*.76+r*sin(t)*.65)*s) for r in (.009,.025)])
    kit.loft("Jewellery","Moon inlay",moon,"gold","spine_2",False,.001)
    blossom(kit,(.008*s,cy-d-.021*s,z+.008*s),.011*s,"spine_2","gold")
    for sign in (-1, 1, 0):
        def sprig(t):
            if not sign:
                return outfit["skirt_point"](.085*(t-.55),kit.fit.bottom+(.218+.105*t)*s,.021)
            return outfit["skirt_point"](sign*(.56+.119*sin(pi*t)-.047*t),
                                        kit.fit.bottom+(.264+.245*t)*s,.033)
        size = 1 if sign else .59
        kit.sweep("Trim","Vine",[sprig(t) for t in np.linspace(0,1,13)],
                  [.00165*s*size]*13,"gold","Hem",1.)
        for i,t in enumerate((.14,.43,.68,.96)):
            blossom(kit,sprig(t),(.012+.007*t)*s*size,"Hem","gold","Trim")
            base = np.asarray(sprig(t-.1))
            dx = (1 if i%2 else -1)*size*s
            # Crease down the midrib, with the tip turned away from the panel.
            leaf = [[base+[dx*.037*u, -s*(.002+.006*u+.004*(1-abs(v))),
                           s*size*(.027*u+.011*v*width)] for v in (-1,0,1)]
                    for u,width in ((0,.02),(.45,1),(.8,.53),(1,.015))]
            kit.loft("Trim","Osmanthus leaf",leaf,"gold","Hem",False,.0009)
        if sign and streamers:
            sash(kit, sign, outfit["waist"], outfit["jacket"])


def sash(kit, sign, waist, wrap):
    """Twist the ribbon across its guide and blend the end back to the belt."""
    from mathutils.bvhtree import BVHTree
    from wardrobe import blend
    s = kit.s
    z,w,d,cy = waist
    spine = kit.anchors("spine_3")
    tree = BVHTree.FromPolygons([v.co for v in wrap.data.vertices],
                               [tuple(f.vertices) for f in wrap.data.polygons])
    start = tree.ray_cast((sign*.112*s, s, spine[2]+.135*s), (0,-1,0))[0]
    if start is None:
        raise ValueError("Unable to attach sash at shoulder blade")
    start = np.array(start)
    start[1] += .009*s
    jewel(kit,start,[.019*s,.012*s,.019*s],"gold","spine_3")
    end = np.array([sign*.65*w, cy+.86*d, z])
    rows = []
    for t in np.linspace(0, 1, 45):
        wave = sin(pi*t)
        p = (1-t)*start+t*end + s*np.array([
            sign*(.592+.036*sign)*wave,
            .238*wave+.025*sin(2*pi*t),
            .291*sin(tau*t)+.034*sign*wave])
        twist = -.25 + 1.14*pi*t+.24*sign
        angle = np.arctan2(end[2]-start[2] + s*(.291*tau*cos(tau*t)+.034*sign*pi*cos(pi*t)),
                           sign*(end[0]-start[0])+s*(.592+.036*sign)*pi*cos(pi*t))
        half = (.012+.036*wave**.59)*s
        cross = np.array([-sign*sin(angle)*cos(twist),sin(twist),cos(angle)*cos(twist)])
        rows.append([p+half*(u*cross + np.array([0.,.17*(1-abs(u)),0.]))
                     for u in (-1,0,1)])
    kit.loft("Streamer","Floating sash",rows,"blue",
             lambda i,p: blend("spine_3","spine_2", (i-32)/12),False,.0009)
