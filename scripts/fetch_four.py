"""Cache public OANDA-labelled M5 history for cross-broker research."""
from pathlib import Path
from urllib.request import urlopen
from concurrent.futures import ThreadPoolExecutor
import json
import time
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]/'data/raw/four'
NAMES = dict(US500='SPX500USD_US-SPX-500', NAS100='NAS100USD_US-Nas-100',
             XAUUSD='XAUUSD_Gold', XAGUSD='XAGUSD_Silver')
MONTHS = pd.period_range('2022-01','2026-11',freq='M')


def download(task):
    s,m,rev=task
    path=ROOT/s/f'{m}.parquet'
    if path.exists():
        return
    name='OANDA_'+NAMES[s]
    url=f'https://huggingface.co/datasets/bunqi/{name}/resolve/{rev}/5/{name}_5_{m}-01_to_{m}-{m.days_in_month}.parquet'
    for n in range(3):
        try:
            data=urlopen(url,timeout=35).read()
            if data[:4]!=b'PAR1' or data[-4:]!=b'PAR1':
                raise ValueError(path)
            path.write_bytes(data)
            return
        except OSError as exc:
            if n==2 or getattr(exc,'code',None) in (403,404,429):
                print(s,m,exc,flush=True)
                return
            time.sleep(2+n)


if __name__=='__main__':
    ROOT.mkdir(parents=True,exist_ok=True)
    manifest=ROOT/'revisions.json'
    if not manifest.exists():
        revs={s:json.load(urlopen('https://huggingface.co/api/datasets/bunqi/OANDA_'+q))['sha'] for s,q in NAMES.items()}
        manifest.write_text(json.dumps(revs))
    revs=json.loads(manifest.read_text())
    for s in NAMES:
        (ROOT/s).mkdir(exist_ok=True)
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(download,[(s,m,revs[s]) for m in reversed(MONTHS) for s in NAMES]))
