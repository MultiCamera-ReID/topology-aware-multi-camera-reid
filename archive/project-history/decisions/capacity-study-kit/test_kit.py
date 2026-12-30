"""Run from patched repository root. No network, project models, or database needed."""
import ast
from pathlib import Path
import sys
import tempfile
import unittest
import types
import numpy as np
from PIL import Image

import audit
import capacity
import compare_batches

sys.path.insert(0, str(Path.cwd()))


def read_functions(file, names, ns):
    tree = ast.parse(Path(file).read_text(encoding="utf8"))
    tree.body = [f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name in names]
    exec(compile(tree, file, "exec"), ns)
    return ns


class Synthetic:
    def __init__(self):
        self.calls = []
    def encode(self, paths, batch_size):
        self.calls.append(len(paths))
        return np.array([np.random.default_rng(int(i)).standard_normal(1280) for i in paths], dtype="f")


class Capacity(unittest.TestCase):
    def test_model(self):
        data = capacity.model()
        self.assertEqual(data["nominal_5min_segments"], 48384)
        self.assertEqual(data["automatic_delete_ceiling_per_day"], 144000)
        self.assertAlmostEqual(data["jpeg_per_day"], 2685624.08, places=2)
        self.assertIsNone(data["recovery_hours_after_2h_loss"])
        self.assertEqual(capacity.model(rate=30)["recovery_hours_after_2h_loss"], 8)

    def test_coverage(self):
        stages = dict(tracking="t", appearance="a", semantic="s")
        def at(n):
            return f"2026-12-26T00:00:{n:02d}+00:00"
        plan = dict(site="s", persisted="queued", pgvector="x", delete_queue=0,
                    scope=dict(starts_at=at(2), ends_at=at(32),camera_ids=["A","B"], features=stages))
        def rows(cam,id,start,end):
            return [dict(camera=cam, stage=k, fingerprint=v, start=at(start), end=at(end),
                         state="complete", outputs=0, active=True, current=True, segment=id)
                    for k,v in stages.items()]
        r = rows("A",1,0,10) + rows("A",2,5,20) + rows("B",3,25,45) + rows("A",4,20,32)
        r[-1]["fingerprint"]="changed"
        result = audit.coverage(plan,r)
        self.assertEqual(result["complete_current_camera_s"], 25)
        self.assertEqual(result["uncovered_by_camera_s"], {"A":12, "B":23})
        self.assertEqual(result["overlapping_complete_intervals_s"],5)
        self.assertEqual(result["invalid_or_incomplete"],1)
        r[-1].update(fingerprint="s", current=False)
        self.assertEqual(audit.coverage(plan,r)["complete_current_camera_s"],25)
        self.assertEqual(audit.coverage(plan,r[:-1])["complete_current_camera_s"],25)

    def test_media(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            path=root/"v2_media"/"site"/"work-c0-t1-1.jpg"
            path.parent.mkdir(parents=True)
            Image.new("RGB", (4,5)).save(path)
            loc="v2_media/site/"+path.name
            out=audit.media_check(root,"site",[loc,loc,"v2_media/site/absent.jpg","../escape.jpg"])
            self.assertEqual(out["distinct"],3)
            self.assertEqual(sum(out["errors"].values()),2)
            self.assertEqual(out["verified_logical_bytes"],path.stat().st_size)
            self.assertEqual(len(compare_batches.select(path.parent,10)),1)


class Worker(unittest.TestCase):
    file="scripts/processing/archive_worker.py"

    def test_grouping(self):
        fn=read_functions(self.file,{"_appearance_items"},{})["_appearance_items"]
        tracks={}
        offset=0
        for key in range(736):
            n=3 if key<77 else 2
            tracks[key]=list(range(offset,offset+n))
            offset+=n
        self.assertEqual(offset,1549)
        encoder=Synthetic()
        orig=fn(tracks,encoder,0)
        self.assertEqual(len(encoder.calls),736)
        encoder.calls.clear()
        new=fn(tracks,encoder,16)
        self.assertEqual(len(encoder.calls),97)
        self.assertEqual(orig,new)
        self.assertEqual(fn({},encoder,16),[])
        with self.assertRaises(ValueError):
            fn({},encoder,129)
        with self.assertRaises(ValueError):
            fn({1:[1]},types.SimpleNamespace(encode=lambda *a,**k:[]),16)
        out=compare_batches.run({1:[1],2:[2,3],3:[4,5,6]},encoder,fn,2,2)
        self.assertAlmostEqual(out["min_cosine_to_baseline"],1)

    def test_roles(self):
        from unittest.mock import MagicMock
        class End(BaseException): pass
        for role, expected in [("all",["probe","text","v1","claim"]),("text",["text"]),("ingest",["probe","v1","claim"])]:
            events=[]
            def finish(n):
                raise End()
            api=MagicMock()
            def request(_,path,body):
                events.append(path.rsplit("/",1)[-1])
                return {}
            api.request=request
            ns=dict(os=types.SimpleNamespace(getenv=lambda key,default:role if key=="ARCHIVE_ROLE" else default,
                                            getpid=lambda:1), socket=MagicMock(),time=types.SimpleNamespace(sleep=finish, monotonic=lambda: 1),
                    logging=MagicMock(),LOG=MagicMock(),load_dotenv=MagicMock(),processing_device=lambda:"cpu",
                    Api=lambda url:api,load_encoder=MagicMock(),text_query=lambda a:events.append("text"),
                    v1_semantic_batch=lambda a:events.append("v1"),
                    answer_archive_probe=lambda a:events.append("probe"))
            fn=read_functions(self.file,{"main"},ns)["main"]
            with self.assertRaises(End):
                fn()
            self.assertEqual(events,expected)


if __name__=="__main__":
    unittest.main(verbosity=2)
