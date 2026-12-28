"""Content-addressed research registry. No activation or execution capability."""
import hashlib
import json
import os
import tempfile
from dataclasses import asdict
from pathlib import Path
from math import isfinite
from .intelligence import FEATURE_VERSION, evaluate


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


class Registry:
    def __init__(self, root):
        self.root=Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def register(self, model, training_rows, validation_rows, *, dataset_id):
        if not dataset_id or not training_rows or not validation_rows:
            raise ValueError("dataset and nonempty splits required")
        identities={(r.feature.contract,r.feature.source,r.feature.kind,r.horizon)
                    for r in training_rows+validation_rows}
        if len(identities)!=1:
            raise ValueError("mixed provenance, contract or horizon")
        if max(r.end for r in training_rows)>=min(r.feature.timestamp for r in validation_rows):
            raise ValueError("overlapping training labels and validation")
        if model.horizon!=training_rows[0].horizon:
            raise ValueError("model horizon mismatch")
        contract,source,kind,horizon=next(iter(identities))
        record={"feature_version":FEATURE_VERSION,"dataset_id":dataset_id,
                "contract":contract,"source":source,"kind":kind,"horizon":horizon,
                "training_sha256":hashlib.sha256(canonical([asdict(r) for r in training_rows])).hexdigest(),
                "validation_sha256":hashlib.sha256(canonical([asdict(r) for r in validation_rows])).hexdigest(),
                "training_end":max(r.end for r in training_rows),
                "validation_start":min(r.feature.timestamp for r in validation_rows),
                "model":asdict(model),"metrics":evaluate(model,validation_rows),
                "status":"research_only"}
        raw=canonical(record)
        ident=hashlib.sha256(raw).hexdigest()
        dest=self.root/(ident+".json")
        temp=None
        try:
            with tempfile.NamedTemporaryFile(dir=self.root,delete=False) as f:
                temp=Path(f.name)
                f.write(raw); f.flush(); os.fsync(f.fileno())
            try:
                os.link(temp,dest)
            except FileExistsError:
                if dest.read_bytes()!=raw:
                    raise ValueError("registry integrity failure")
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
        return ident

    def read(self, ident):
        if len(ident)!=64 or any(c not in "0123456789abcdef" for c in ident):
            raise ValueError("invalid model ID")
        raw=(self.root/(ident+".json")).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=ident:
            raise ValueError("registry integrity failure")
        return json.loads(raw)

    def compare(self, champion, challenger):
        a,b=self.read(champion),self.read(challenger)
        fields=("feature_version","dataset_id","contract","source","kind",
                "horizon","training_sha256","validation_sha256")
        if any(a[k]!=b[k] for k in fields):
            raise ValueError("incomparable research candidates")
        x,y=a["metrics"]["rmse_ticks"],b["metrics"]["rmse_ticks"]
        if not all(isfinite(v) and v>=0 for v in (x,y)):
            raise ValueError("invalid metric")
        return {"champion":champion,"challenger":challenger,
                "champion_rmse":x,"challenger_rmse":y,
                "lower_error":challenger if y<x else champion,
                "promotion":"disabled","live_eligible":False}
