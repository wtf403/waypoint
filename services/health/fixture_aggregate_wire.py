"""Emit only explicitly fictional native-projection snapshots through actual store.
Run with `python -m health.fixture_aggregate_wire` on a non-root fixture user.
No service, network, OS/device or account reads. Print synthetic response only.
"""
import json
from .test_aggregate_e2e import FictionalFlow,WIRE,sec

def build():
    f=FictionalFlow();f.setUp()
    try:
        grants={row['metric']:f.ctx(row['metric']) for row in WIRE};f.now=sec('2042-05-03');out={}
        for row in WIRE:
            _,publisher,reader=grants[row['metric']];assert f.send(publisher,row)[0]==200
            out[row['metric']]=f.read(reader,row['metric'])
        return out
    finally:f.doCleanups()
if __name__=='__main__':print(json.dumps(build(),indent=2))
