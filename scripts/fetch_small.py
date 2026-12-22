"""Public reference prices only, no account connection."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen
from zipfile import ZipFile
from io import BytesIO
import time
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]/'data/raw/small'
ASSETS = ('ETH','LTC','BCH','XLM','BTC')


def fetch(pair):
    asset,month=pair
    name=f'{asset}USDT'
    file=ROOT/f'{name}-15m-{month}.zip'
    if file.exists():
        return
    for i in range(3):
        try:
            url=f'https://data.binance.vision/data/spot/monthly/klines/{name}/15m/{file.name}'
            blob=urlopen(url,timeout=25).read()
            if ZipFile(BytesIO(blob)).testzip() is not None:
                raise ValueError(file.name)
            file.write_bytes(blob)
            return
        except OSError as e:
            if i==2:
                print(file.name,e,flush=True)
            time.sleep(1+i)


if __name__=='__main__':
    ROOT.mkdir(exist_ok=True,parents=True)
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(fetch,[(s,m) for m in reversed(pd.period_range('2022-01','2026-11',freq='M')) for s in ASSETS]))

