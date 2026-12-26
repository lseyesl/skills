"""Offline release checks. Run with python tests/smoke.py in a clean extraction."""
from pathlib import Path
import json,os,subprocess,sys,tempfile
import numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from movement.format import read,rig_info,fit_sparse,KEY_COUNTS
from movement.export import bvh
from motion import rebuild
from movement import rig

def check(output):
    x=np.asarray(output['poses'])
    assert x.ndim==2 and x.shape[1]==207 and np.isfinite(x).all()
    assert np.max(np.abs(np.linalg.norm(x[:,3:].reshape(-1,4),axis=1)-1))<1e-4
    assert output['duration']>0 and np.max(np.ptp(x,axis=0))>1e-5

def motion_check():
    # Clips whose answer is known: the rest pose with one fault put into each.
    from scipy.spatial.transform import Rotation
    from movement.check import measure
    t=np.linspace(0,2,61)
    def clip(root=None,**turns):
        x=np.zeros((61,207));x[:,1]=.91;x[:,6::4]=1
        if root is not None:x[:,:3]+=root
        for name,(frames,deg) in turns.items():
            k=3+4*[rig.labels[j] for j in rig.ids].index(name)
            x[frames,k:k+4]=Rotation.from_euler('x',np.asarray(deg).reshape(-1,1),degrees=True).as_quat()
        return measure(dict(duration=2,poses=x))
    kinds=lambda m:{e['kind'] for e in m['found']}
    still=clip()
    assert not still['found'] and abs(still['load']-1)<1e-6 and still['stood']>1.8
    glide=clip(np.outer(.015*(1-np.cos(np.pi*np.clip(t-.5,0,1))),[1,0,0]))
    assert kinds(glide)=={'slide'} and abs(glide['slide']-.03)<1e-4 and len(glide['found'])==4
    pop=clip(rightUpperArm=(30,5))
    assert kinds(pop)=={'pop'} and [e['at'] for e in pop['found']]==[1.0]
    assert kinds(clip(rightIndexProximal=(slice(None),130)))=={'fingers'} and not clip(rightIndexProximal=(slice(None),90))['found']
    # Reproduce a small stationary-world hand defect below the fold threshold.
    turn=np.linspace(0,45,len(t))
    bases=['rightIndexProximal','rightMiddleProximal','rightRingProximal','rightLittleProximal','rightThumbMetacarpal']
    stuck={k:(slice(None),-turn) for k in bases}
    assert 'follow' in kinds(clip(rightHand=(slice(None),turn),**stuck))
    assert 'follow' not in kinds(clip(rightHand=(slice(None),turn),**{bases[0]:stuck[bases[0]]}))
    # One leg lifted with the weight left between the feet.
    assert kinds(clip(leftUpperLeg=(slice(None),-30)))=={'balance'}
    sway=clip(np.outer(.1*np.sin(2*np.pi*t),[1,0,0]))
    assert abs(sway['grip']-.1*(2*np.pi)**2/9.81)<.02 and {'slide','balance'}<=kinds(sway)
    for pull in (1,2):
        hop=clip(np.outer(np.maximum(0,2.4*pull*(t-.7)-.5*9.81*pull*(t-.7)**2),[0,1,0]))
        assert hop['flights']==1 and abs(hop['flight']-pull)<.02 and ('fall' in kinds(hop))==(pull==2)

def check_hands():
    from movement.compose import author
    from movement.check import measure
    for side in ('left','right'):
        for kind,args in [('wave',dict(side=side,size=.85)),('arm',dict(side=side,lift=55,bend=55)),
                          ('walk',dict(count=4,side=side)),('squat',dict(depth=.31))]:
            events=[dict(kind=kind,at=.4,duration=2.4,**args)]
            events.append(dict(kind='rotate',joint=9 if side=='left' else 35,at=.7,duration=1.1,xyz=[8,3,2]))
            raw=author(dict(label='follow',seconds=3.3,events=events))
            for track in [raw]+([rebuild(raw,21)] if kind=='wave' else []):
                m=measure(track)
                assert not any(e['kind'] in ('fingers','follow') for e in m['found']), (kind,side)
                # The scene controller has no authored finger overrides. All local
                # phalange rotations must stay put even through a wrist rotation.
                q=np.array(track['poses'])[:,3:].reshape(-1,51,4)
                ix=[i for i,j in enumerate(rig.ids) if 10<=j<=24 or 36<=j<=50]
                assert np.min(abs((q[:,ix]*q[0,ix]).sum(-1)))>.9999
    for entry in read(root/'examples/index.json'):
        m=measure(read(root/entry['path']))
        assert not any(e['kind'] in ('fingers','follow') for e in m['found']),entry['id']

def run():
    assert rig_info()==read(root/'rig.json')
    catalog=read(root/'examples/index.json')
    assert len({e['id'] for e in catalog})==len(catalog)==18
    assert [e['number'] for e in catalog]==[8,9,10,12,13,14,16,17,21,23,25,26,27,28,30,31,32,35]
    assert {x.stem for x in (root/'examples').glob('*.json')}=={'index',*(e['id'] for e in catalog)}
    assert not list((root/'recipes').glob('*.json'))
    def generate(path,*args):
        subprocess.run([sys.executable,'-B',str(root/'motion.py'),*args,'--out',str(path)],check=True,cwd=path.parent)
        clip=read(path);check(clip);return clip
    with tempfile.TemporaryDirectory() as temp:
        folder=Path(temp)
        for e in catalog:
            name=e['id']
            sample=read(root/e['path']);check(sample)
            clip=generate(folder/(name+'.json'),'--example',name)
            if e['solver']=='clip':
                assert clip['controller']=='template' and clip['poses']==sample['poses']
                if name=='chop-wrist':
                    stage=clip['kitchen']
                    assert len(stage['setup']['cuts'])==7 and len(clip['poses'])==705
                    assert stage==sample['kitchen']
                    assert all(0<t<clip['duration'] for t in stage['setup']['cuts'])
                    assert len(clip['props']['knife']['xyz_xyzw'])==705
                    assert len(stage['channels'])==14*705 and len(stage['pieces'])==1409*7*3
            else:
                assert clip['controller']==('coordinated-run' if name=='run' else name)
                assert np.allclose(clip['poses'],sample['poses'],atol=1e-4)
        # A test signal verifies reconstruction independently of the motion catalog.
        signal=np.zeros((41,207))
        signal[:,1]=.91
        signal[:,6::4]=1
        u=np.arange(41)*np.pi/40
        ix=3+4*list(rig.ids).index(34)
        signal[:,ix]=np.sin(.18*np.sin(u))
        signal[:,ix+3]=np.cos(.18*np.sin(u))
        curve=dict(duration=2,poses=signal.tolist())
        for n in KEY_COUNTS:
            anim=rebuild(curve,n);check(anim)
            assert len(anim['inputTicks'])==n
        dest=folder/'output.bvh'
        bvh(dest,anim)
        text=dest.read_text('ascii')
        assert text.count('JOINT ')==50 and text.startswith('HIERARCHY\nROOT hips')
        table=np.loadtxt(text.split('Frame Time: ')[1].splitlines()[1:])
        assert table.shape==(len(anim['poses']),156) and np.isfinite(table).all()
        sparse=dict(duration=2,grid=[0,10,20,30,40],poses=curve['poses'][::10])
        check(rebuild(sparse))
        try:fit_sparse(dict(sparse,grid=[0,5,5,6,40]))
        except ValueError:pass
        else:raise AssertionError('Invalid times accepted')
        try:fit_sparse(read(root/'examples/run.json'))
        except ValueError:pass
        else:raise AssertionError('Moving feet accepted')
        report=folder/'walk-check.json'
        subprocess.run([sys.executable,'-B',str(root/'motion.py'),'--check',str(root/'examples/walk.json'),'--out',str(report)],
                       check=True,cwd=folder,stdout=subprocess.DEVNULL)
        assert {'found','slide','pop','fall','load','grip'}<=set(read(report))
    motion_check()
    check_hands()
    print('PASS | 18 examples | 7 cuts | 3 reconstruction budgets | BVH | custom poses | guards | motion check | finger follow')

if __name__=='__main__':run()
