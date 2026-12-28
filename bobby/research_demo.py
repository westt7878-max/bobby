"""Reproducible synthetic research demonstration, never connected to execution."""
from dataclasses import asdict
import hashlib
import random
from tempfile import TemporaryDirectory
from .marketdata import QuoteEvent
from .intelligence import FeatureEngine, NS, HORIZONS, labels, split, train, agents
from .registry import Registry


def demo(seed=17, seconds=480):
    if seconds<300:
        raise ValueError("research demo requires at least 300 seconds")
    rng=random.Random(seed)
    base=1767225600*NS
    engine=FeatureEngine()
    features=[]
    levels={"MESH6":24000,"MNQH6":80000}
    for t in range(seconds):
        for i,contract in enumerate(levels):
            levels[contract]+=rng.randint(-3,3)
            now=base+t*NS+i
            event=QuoteEvent(contract,now,now,t*2+i,levels[contract],levels[contract]+1,
                             rng.randint(1,20),rng.randint(1,20),"m3_fixture","synthetic")
            f=engine.push(event)
            if f is not None:
                features.append(f)
    contract="MESH6"
    cutoff=base+seconds//2*NS
    models=[]
    comparisons=[]
    records=[]
    dataset_id=hashlib.sha256(f"m3_fixture:{seed}:{seconds}".encode()).hexdigest()
    with TemporaryDirectory() as root:
        registry=Registry(root)
        for horizon in HORIZONS:
            rows=labels([f for f in features if f.contract==contract],horizon)
            training,validation=split(rows,cutoff)
            ids=[]
            for index in range(4):
                model=train(training,index,horizon)
                ident=registry.register(model,training,validation,dataset_id=dataset_id)
                models.append(model)
                ids.append(ident)
                record=registry.read(ident)
                records.append({"id":ident,"index":index,"horizon":horizon,
                    "training_samples":sum(model.counts),**record["metrics"],
                    "status":record["status"]})
            comparisons.extend(registry.compare(ids[0],ident) for ident in ids[1:])
    f=next(f for f in reversed(features) if f.contract==contract)
    return {"release":"0.3.0-alpha","mode":"SYNTHETIC RESEARCH ONLY",
            "genuine_data":"blocked","execution":"disabled",
            "dataset_id":dataset_id,"feature_count":len(features),
            "latest_feature":asdict(f),"agents":agents(f,models),
            "models":records,"comparisons":comparisons,
            "warning":"Fixture-only validation; no independent final test, no financial performance claim."}
