"""Cache five previously unused years of minute bars for the offline test."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen
import time

BASE = ('https://huggingface.co/datasets/loppy03/fx-ticks-dukascopy/resolve/'
        '9746ad5152dd3e2ee265fa20188c6d4956fa9a75/gbpusd/1min/')
CACHE = Path(__file__).resolve().parents[1]/'data/raw/dukas_m1'


def fetch(name):
    dest = CACHE/name
    if dest.exists():
        return
    for retry in range(3):
        try:
            with urlopen(BASE+name, timeout=45) as response:
                blob = response.read()
            if not (blob[:4] == blob[-4:] == b'PAR1'):
                raise ValueError('Expected parquet file')
            dest.write_bytes(blob)
            return
        except OSError as e:
            if retry==2 or getattr(e, 'code', None) in (403,429):
                raise
            time.sleep(3)


if __name__ == '__main__':
    CACHE.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch,[f'{y}-{m:02d}.parquet' for y in range(2015,2020) for m in range(1,13)]))
