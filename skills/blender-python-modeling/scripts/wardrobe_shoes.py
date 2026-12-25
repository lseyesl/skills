"""Separate foot lasts from convex supporting lines at each height."""
from math import tau
import numpy as np
from wardrobe_accessories import blossom


def envelope(points, clearance, count=24):
    """Circumscribed convex polygon. Equal angle indices give stable loft correspondence."""
    angles = np.arange(count)*tau/count
    normals = np.column_stack((np.sin(angles), -np.cos(angles)))
    offsets = (points @ normals.T).max(axis=0) + clearance
    return np.array([np.linalg.solve(normals[[i-1, i]], offsets[[i-1, i]]) for i in range(count)])


def slippers(kit, *, sole=.018, ease=.006, cuff=.118):
    if not .001 <= ease <= .025 or not .003 <= sole <= .05 or not .095 <= cuff <= .16:
        raise ValueError("Check sole, ease and cuff in metres")
    s = kit.s
    floor = kit.fit.bottom
    for side, sign in (("right",-1),("left",1)):
        bone = side+"_foot"
        foot = kit.fit.surface(bone)
        xyz = kit.fit.surface("skin_exterior")
        leg = xyz[(sign*xyz[:,0]>0) & (xyz[:,2]<floor+(cuff+.032)*s)]
        def ring(level, lower, clearance):
            subset = leg[leg[:,2] >= floor+lower*s]
            if not len(subset):
                raise ValueError("Could not fit the ankle")
            xy = envelope(subset[:,:2],clearance*s)
            return [(x,y,floor+level*s) for x,y in xy]
        rows = [ring(-sole-.005,-1,ease), ring(-.006,-1,ease+.004), ring(.002,-1,ease+.003)]
        rows.insert(0,[(x,y,z) for x,y,z in rows[0]])
        rows[0] = [(float(foot[:,0].mean())+.01*(x-foot[:,0].mean()),
                    float(foot[:,1].mean())+.01*(y-foot[:,1].mean()),z) for x,y,z in rows[0]]
        kit.loft("Shoes","Outsole "+side,rows,"sole",bone,thick=0)
        kit.mesh("Shoes","Sole centre",rows[0],[tuple(reversed(range(len(rows[0]))))],"sole",bone)
        kit.loft("Shoes","Welt "+side,[ring(h,-1,ease+.004) for h in (-.003,.004)],"gold",bone)
        rows = [ring(h,lo,ease) for h,lo in ((-.003,-1),(.035,-1),(.054,.03),(.077,.05),
                                            (.094,.073),(cuff,.087))]
        kit.loft("Shoes","Vamp "+side,rows,"jade",bone,thick=.002)
        kit.loft("Shoes","Embroidered binding",[ring(h,.073,ease+.003)
                 for h in (cuff-.01,cuff)],"gold",bone)
        toe = foot[foot[:,1]<foot[:,1].min()+.04*s].mean(0)
        blossom(kit,(toe[0],foot[:,1].min()-ease*s,floor+.039*s),.016*s,bone,part="Shoes")
