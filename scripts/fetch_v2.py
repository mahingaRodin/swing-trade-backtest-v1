"""Fetch pinned public minute archives without touching V1."""
from scripts.get_dukas_m1 import BASE, CACHE, ThreadPoolExecutor, urlopen, time

ROOT = CACHE.parent / 'v2'


def download(task):
    symbol, year, month = task
    path = ROOT / symbol / f'{year}-{month:02}.parquet'
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return
    for retry in range(3):
        try:
            with urlopen(BASE.replace('gbpusd', symbol.lower()) + path.name, timeout=40) as f:
                data = f.read()
            if data[:4] != b'PAR1' or data[-4:] != b'PAR1':
                raise ValueError(path)
            path.write_bytes(data)
            return
        except OSError as exc:
            if retry == 2 or getattr(exc,'code',0) in (403,429):
                print(path, exc, flush=True)
                return
            time.sleep(3)


if __name__ == '__main__':
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(download, [(s,y,m) for y in range(2025,2019,-1)
                                 for m in range(1,13) for s in ('EURUSD','GBPUSD')]))
