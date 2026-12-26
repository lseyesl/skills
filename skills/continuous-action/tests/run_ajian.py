"""Explicit, offline Ajian group. Host SciPy + Node, Blender with DollKit dependencies."""
import json
from pathlib import Path
import subprocess
import sys
import uuid

import numpy as np

here = Path(__file__).resolve().parents[1]
out = here.parents[1]/'evals/runs'/('ajian-'+uuid.uuid4().hex)
out.mkdir(parents=True)
print('AJIAN_RUN',out,flush=True)
blender = [sys.argv[1],'-b','--factory-startup','--disable-autoexec','--python-exit-code','2','-P']
cli = [sys.executable,here/'scripts/ajian_motion.py']


def call(*args):
    subprocess.run(args,check=True,timeout=360)


call(sys.executable,here/'vendor/ajian-motion/tests/smoke.py')
call(sys.executable,here/'tests/test_ajian.py')
call(*cli,'--viewer',out/'index.html')
call(*cli,'--example','walk','--bvh','--output',out/'walk')
call(*blender,here/'scripts/mocap_features.py','--',out/'walk/motion.bvh',out/'bvh.json','--map','ajian')
src, other = [json.loads((out/file).read_text()) for file in ('walk/features.json','bvh.json')]
assert src['frames']==other['frames']==[1,241] and abs(src['fps']-other['fps'])<1e-5
for key in ('hips','ank_l','ball_r','ua_l','fa_r','head_rot','chest_rot','hips_rot'):
    assert np.allclose([r[key] for r in src['data']],[r[key] for r in other['data']],atol=1e-5),key
(out/'recipe.json').write_text(json.dumps(dict(label='wrist', seconds=3, events=[
    dict(kind='rotate',joint=35,at=.5,duration=2,xyz=[0,0,45])])))
call(*cli,'--scene',out/'recipe.json','--output',out/'gesture')
call(*blender,here/'tests/blender_ajian.py','--',out)
print('AJIAN_INTEGRATION_OK')
