"""Exercise the actual final command with synthetic evidence files."""
import hashlib
import math
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from test_module_ledger import item, ledger
from repair_progress import read_progress


class FinalDeliveryTests(unittest.TestCase):
    def test_final_cli(self):
        with tempfile.TemporaryDirectory() as work:
            base = Path(work)

            def write(name, data):
                raw = json.dumps(data).encode()
                (base / name).write_bytes(raw)
                return {"path": name, "sha256": hashlib.sha256(raw).hexdigest()}

            record = ledger("final", [item("hull", "primary", "matched")])
            bundle = {"ledger": write("ledger.json", record), "model": write("model.glb", "fixture")}
            guides = [write(name + ".png", name) for name in ("front", "side")]
            review = {"status": "passed", "finding": "fixture", "construction_images": guides}
            design = {"schema_version": 1, "purpose": "fixture", "pose": "fixed", "readiness": "passed",
                      "allowed_regions": ["hull"], "review_artifacts": ["front.png"],
                      "checks": {key: {"status": "passed", "finding": "fixture"} for key in
                                 ("pose", "proportions", "projection", "structure", "appearance", "axes")},
                      "views": {Path(g["path"]).stem: {"image": g["path"], "sha256": g["sha256"],
                                "role": "controlling", "controls": ["hull"], "finding": "fixture"} for g in guides}}
            bundle["multiview_review"] = write("design.json", design)
            prep = {"task_id": "test", "schema_version": 1, "purpose": "fixture", "reason": "fixture",
                    "style_selection": {"id": "unlisted", "reason": "Synthetic calibration fixture"},
                    "route": "existing_reviewed", "source_images": guides, "construction_images": guides,
                    "existing_review": write("existing.json", review), "facts": {"projection": "orthographic",
                    "needs_hidden_shape": False, "needs_pose_normalization": False}}
            bundle["preparation"] = write("prep.json", prep)
            for field in ("structural_report", "contact_sheet", "perspective_view"):
                bundle[field] = write(record["final_review"][field], field)
            picture = write("comparison.png", "synthetic")
            camera = {"resolution": [640, 480], "projection_matrix": list(range(16)), "world_matrix": list(range(16))}
            shot = {"image": picture, "camera": camera}
            view = {"before": shot, "after": shot, "model_sha256": bundle["model"]["sha256"], "comparison": picture}
            view.update(name="front", reference=guides[0])
            side = dict(view, name="side", reference=guides[1])
            bundle.update(views=[view, side], actionable_items=[], regions={"hull": {
                "local": picture, "surroundings": picture, "state": "reviewed"}})

            def run(*args):
                write("review.json", bundle)
                cmd = [sys.executable, str(SCRIPTS / "validate_module_ledger.py"), "ledger.json", *args]
                result = subprocess.run(cmd, cwd=base, capture_output=True, text=True)
                report = json.loads(result.stdout)
                self.assertEqual(result.returncode == 0, report["ready_to_claim_complete"])
                return report["ready_to_claim_complete"]

            args = ["--model", "model.glb", "--review", "review.json"]
            def camera_matrix(yaw):
                a = math.radians(yaw)
                return [math.cos(a), 0, math.sin(a), 0, math.sin(a), 0, -math.cos(a), 0,
                        0, 1, 0, 0, 0, 0, 0, 1]

            self.assertFalse(run(*args))  # Orthographic comparisons alone miss diagonal defects.
            diagonals = {"front_world_matrix": camera_matrix(0), "model_sha256": bundle["model"]["sha256"]}
            bundle["diagonal_review"] = diagonals
            for name, angle in (("front_left_45", -45), ("front_right_45", 45)):
                self.assertFalse(run(*args))
                diagonals[name] = dict(world_matrix=camera_matrix(angle), status="passed", finding="Hull edge continuous",
                                       clay=write(name + "-clay.png", name + " clay"),
                                       material=write(name + "-material.png", name + " material"))
            right = diagonals["front_right_45"]
            right["status"] = "open"
            self.assertFalse(run(*args))
            right["status"] = "passed"
            right["world_matrix"] = camera_matrix(-45)
            self.assertFalse(run(*args))
            right["world_matrix"] = camera_matrix(45)
            self.assertFalse(run())
            self.assertTrue(run(*args))
            # Persist a partial edit, interrupt a retry, then reopen it at whole-model review.
            progress_path = base / "repair-loop.json"
            baseline = write("source.blend", "visually approved baseline")
            partial = write("partial.blend", "improvement with a visible difference")
            plan = write("modeling-plan.json", {"task_id": record["task_id"]})
            differences = write("repair-differences.md", "R01: side contour differs")
            progress = dict(schema_version=1, task_id=record["task_id"], phase="edit",
                            plan=plan, difference_list=differences, baseline=partial,
                            verified_baseline=baseline, candidate={"path": "retry.blend", "sha256": None},
                            active_item="R01", open_items=[dict(id="R01", state="edit", finding="side contour differs")],
                            last_check=dict(result="partial", scope="local", model=partial, evidence=picture),
                            next_action="Continue R01")
            write(progress_path.name, progress)
            self.assertEqual(read_progress(progress_path)[1], "edit")
            self.assertFalse(run(*args))
            retry = write("retry.blend", "saved but interrupted")
            self.assertEqual(read_progress(progress_path)[1], "verify")
            progress.update(phase="verify", candidate=retry, next_action="Inspect R01")
            progress["open_items"][0]["state"] = "verify"
            write(progress_path.name, progress)
            self.assertEqual(read_progress(progress_path)[0]["active_item"], "R01")
            self.assertFalse(run(*args))
            progress.update(phase="edit", candidate=None, next_action="R01 side view still fails")
            progress["open_items"][0]["state"] = "edit"
            progress["last_check"].update(result="failed", model=retry)
            write(progress_path.name, progress)
            self.assertEqual(read_progress(progress_path)[1], "edit")
            self.assertFalse(run(*args))
            progress.update(phase="final_review", candidate=None, active_item=None,
                            open_items=[], baseline=retry, verified_baseline=retry,
                            next_action="Review the assembled model and export")
            progress["last_check"].update(result="passed", model=retry, scope="local")
            write(progress_path.name, progress)
            self.assertFalse(run(*args))  # Local pass does not stand in for export readback.
            progress.update(phase="triage", open_items=[
                dict(id="R01", state="edit", finding="Side contour regressed after assembly")])
            write(progress_path.name, progress)
            self.assertFalse(run(*args))
            progress.update(phase="final_review", open_items=[], next_action="Run the final gate")
            progress["last_check"].update(scope="export_readback", model=bundle["model"])
            bundle["repair_loop"] = write(progress_path.name, progress)
            self.assertTrue(run(*args))
            progress["open_items"].append(dict(id="R01", state="verify", finding="New feedback"))
            write(progress_path.name, progress)
            self.assertFalse(run(*args))  # Bound record is stale after reopening.
            del bundle["repair_loop"]
            self.assertFalse(run(*args))  # The sibling still applies if the reference was dropped.
            progress_path.unlink()
            original = write("uploaded.png", "user original")
            prep["source_images"] = [original]
            bundle["preparation"] = write("prep.json", prep)
            self.assertFalse(run(*args))  # Both generated views pass, original absent.
            direct = dict(source=original, model_sha256=bundle["model"]["sha256"],
                          registration="same frontal pose, aligned at crown and sole",
                          clay=write("white.png", "white model"), final_render=shot["image"],
                          comparison=write("overlay.png", "source-model overlay"),
                          features=[dict(module=m["id"], feature=f, status="matched", finding="aligned")
                                    for m in record["modules"] for f in m["signature_features"]])
            bundle["original_comparisons"] = [direct]
            self.assertTrue(run(*args))
            direct["features"][0]["status"] = "open"
            self.assertFalse(run(*args))
            direct["features"][0]["status"] = "matched"
            direct["source"] = guides[0]
            self.assertFalse(run(*args))
            del bundle["original_comparisons"]
            prep["source_images"] = guides
            prep["style_selection"] = dict(id="papercraft", reason="layered cut edges",
                                            region="cuff", shape_cue="raised fold", surface_cue="fine grain")
            bundle["preparation"] = write("prep.json", prep)
            self.assertFalse(run(*args))
            style = dict(id="papercraft", region="cuff", model_sha256=bundle["model"]["sha256"],
                         reference_crop=picture, clay=write("clay.png", "clay"), material=write("color.png", "paper"),
                         shape=dict(status="passed", finding="fold reads in silhouette"),
                         surface=dict(status="open", finding="cuff appears uniformly smooth"))
            bundle["style_review"] = style
            self.assertFalse(run(*args))
            style["surface"] = dict(status="passed", finding="fine paper variations agree at final scale")
            self.assertTrue(run(*args))
            style["model_sha256"] = "previous model"
            self.assertFalse(run(*args))
            style["model_sha256"] = bundle["model"]["sha256"]
            bundle["views"].remove(side)
            self.assertFalse(run(*args))
            bundle["views"].append(side)
            view["after"] = dict(shot, camera=dict(camera, resolution=[300, 200]))
            self.assertFalse(run(*args))
            view["after"] = shot
            bundle["actionable_items"].append("repair cuff")
            self.assertFalse(run(*args))
            bundle["actionable_items"].clear()
            region = bundle["regions"].pop("hull")
            self.assertFalse(run(*args))
            bundle["regions"]["hull"] = region
            region.update(state="residual", reason="side unclear", attempt_log=write("attempt.txt", "trial"))
            self.assertFalse(run(*args))
            finding = dict(symptom="missing profile", view="side", change="rebuild profile",
                           result="shape reviewed", model_sha256=bundle["model"]["sha256"],
                           reference_status="missing", reference=guides[1], before=picture,
                           after=write("candidate.png", "trial render"), status="fixed")
            region.update(state="reviewed", visual_findings=[finding])
            self.assertFalse(run(*args))
            finding["reference_status"] = "supplement_reviewed"
            finding["generation_record"] = write("generation.json", {"outputs": [guides[0]]})
            self.assertFalse(run(*args))
            finding["generation_record"] = write("generation.json", {"outputs": [guides[1]]})
            self.assertTrue(run(*args))
            # Reproduces the false close: front looks clean, profile lip disappeared.
            record["modules"][0]["projected_features"] = ["eyes", "lip"]
            bundle["ledger"] = write("ledger.json", record)
            self.assertFalse(run(*args))
            angles = {}
            for angle in ("front", "oblique", "profile"):
                angles[angle] = {"comparison": write(angle + "-crop.png", angle),
                                 "features": {f: {"status": "passed", "finding": "fixture alignment"}
                                              for f in ("eyes", "lip")}}
            projection = {"model_sha256": bundle["model"]["sha256"], "views": angles}
            region["projection_review"] = projection
            self.assertTrue(run(*args))
            profile = angles["profile"]["features"]
            profile["lip"] = {"status": "open", "finding": "lip line faded after removing frontal duplicate"}
            self.assertFalse(run(*args))
            profile["lip"]["status"] = "passed"
            profile["lip"]["finding"] = "lip visible at the guide corner after UV adjustment"
            profile["eyes"]["status"] = "occluded"
            self.assertFalse(run(*args))
            profile["eyes"]["occluder"] = "nose hides far eye; near eye checked"
            self.assertTrue(run(*args))
            comparisons = angles.pop("oblique")
            self.assertFalse(run(*args))
            angles["oblique"] = comparisons
            projection["model_sha256"] = "old revision"
            self.assertFalse(run(*args))
            projection["model_sha256"] = bundle["model"]["sha256"]
            # A provenance failure must not suppress the independent refinement result.
            prep["source_images"] = []
            bundle["preparation"] = write("prep.json", prep)
            def report():
                run(*args, "--output", "result.json")
                return json.loads((base / "result.json").read_text())
            finding["status"] = "open"
            result = report()
            self.assertFalse(result["refinement_evidence_checked"])
            self.assertTrue(any("Continue repair" in err for err in result["errors"]))
            finding.update(status="exhausted", reopen_when="new measured depth")
            region["state"] = "residual"
            result = report()
            self.assertTrue(result["refinement_evidence_checked"])
            self.assertFalse(result["ready_to_claim_complete"])
            prep["source_images"] = guides
            bundle["preparation"] = write("prep.json", prep)
            finding["status"] = "fixed"
            region["state"] = "reviewed"
            write("model.glb", "updated")
            self.assertFalse(run(*args))
