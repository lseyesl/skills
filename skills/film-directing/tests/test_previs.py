import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import previs_plan as pp


class PrevisTest(unittest.TestCase):
    def setUp(self):
        self.p = json.loads((ROOT/'examples/previs.json').read_text(encoding="utf-8"))
        self.shots = json.loads((ROOT/'examples/coverage.json').read_text(encoding="utf-8"))

    def test_camera_only(self):
        base = pp.stage_id(pp.validate(self.p))
        self.p["shots"] = self.shots
        self.assertEqual(base, pp.stage_id(pp.validate(self.p)))
        self.assertEqual(pp.camera(self.p,24)[1], self.shots[0]["end_eye"])
        self.assertEqual(pp.camera(self.p,25)[0],"S02")
        self.p["objects"][-1]["track"][0][1] += 1
        self.assertNotEqual(base,pp.stage_id(self.p))

    def test_contract(self):
        for k,v in [("fps",0),("frames",73),("axis",["A","A"]),("monitor",["missing"]),
                    ("backend","external"),("mode","unknown")]:
            with self.subTest(k=k),self.assertRaises(ValueError):
                pp.validate(dict(self.p,**{k:v}))
        self.shots[1]["start"] -= 1
        with self.assertRaises(ValueError):
            pp.validate(dict(self.p,shots=self.shots))

    def test_no_external_asset(self):
        self.p["objects"][0]["path"] = "file.blend"
        with self.assertRaises(ValueError):
            pp.validate(self.p)

    def test_key_order(self):
        self.p["objects"][-1]["track"][1][0] = 0
        with self.assertRaises(ValueError):
            pp.validate(self.p)

    def test_axis_and_review(self):
        self.assertEqual(pp.axis_side([0,0],[1,0],[0,-1]), -1)
        self.assertEqual(pp.axis_side([0,0],[1,0],[0,1]), 1)
        self.p.update(monitor=["parcel"],windows=[dict(id="parcel",start=0,end=3)])
        rows=[dict(frame=i,side=i-1,shot=str(i),samples=dict(parcel=dict(
              hits=9 if i else 0,xy=[i*.25,0],edge_risk=i==1))) for i in range(3)]
        r=pp.review(self.p,rows)
        self.assertEqual(r["axis_changes"],[2])
        self.assertEqual(r["windows"][0]["inspect"],[0])
        self.assertEqual(r["windows"][0]["edge_risk"],[1])
        self.assertIsNone(r["cuts"][0]["anchor_delta"]["parcel"])
        self.assertEqual(r["cuts"][1]["anchor_delta"]["parcel"],.25)


    def test_event_contract(self):
        import previs_review as review
        events=json.loads((ROOT/'examples/previs-events.json').read_text(encoding="utf-8"))
        review.validate_events(self.p,events)
        for bad in [{"peak":54},{"target":"A.wing"},{"focus":"mystery"},
                    {"rules":[dict(metric="speed",op="max",value=1,level="bad")]}]:
            with self.assertRaises(ValueError):
                review.validate_events(self.p,[dict(events[0],**bad)])

    def test_missing_and_dynamic(self):
        import previs_review as review
        e=dict(start=3,peak=5,rules=[dict(metric="speed",level="hard",op="max",value=5)])
        rows=[dict(frame=i+3,**{m:None for m in review.METRICS}) for i in range(4)]
        for r,v in zip(rows,[0,0,1,0]):
            r['visible']=v
        rows[2]['speed']=10
        a=review.summarize(e,rows)
        self.assertEqual(a['longest_hidden'],2)
        self.assertEqual(a['rules'][0]['unknown'],[3,4,6])
        self.assertEqual(a['rules'][0]['failed'],[5])
        self.assertEqual([r['frame'] for r in a['checkpoints']],[3,5,6])

    def test_rollback(self):
        import previs_review as review
        p=self.p
        q=dict(p,shots=self.shots)
        event=dict(id="a",focus="contact",purpose="read",target="parcel",start=0,peak=5,end=9,
                   rules=[dict(metric="visible",level="hard",op="min",value=.1)])
        def result(plan,fail):
            return dict(plan=review.fingerprint(plan),stage=pp.stage_id(plan),events=[
                dict(event=event,rules=[dict(event["rules"][0],failed=[4] if fail else [],unknown=[])])])
        for old,new,end,pref,want in [(0,0,72,"candidate","candidate"),(0,0,72,"uncertain","original"),
                                      (0,0,71,"candidate","original"),(1,1,72,"candidate","unresolved"),
                                      (0,1,72,"candidate","original"),(1,0,72,"candidate","candidate")]:
            self.assertEqual(review.decide(p,q,result(p,old),result(q,new),[0,end],pref,"checked")["selected"],want)
        with self.assertRaises(ValueError):
            review.decide(p,q,result(p,0),result(p,0),[0,72],"candidate","stale")
        with self.assertRaises(ValueError):
            review.camera_diff(p,dict(q,mode="director"))


if __name__ == "__main__":
    unittest.main()
