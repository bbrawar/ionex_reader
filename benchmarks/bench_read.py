"""
Benchmark read_ionex() on synthetic IONEX files with real product layouts.

Usage::

    python benchmarks/bench_read.py            # default products, 5 repeats
    python benchmarks/bench_read.py -n 10      # more repeats
    python benchmarks/bench_read.py FILE.INX   # time your own files (plain or .gz)

The synthetic files use the grid and map cadence of common products, so the
numbers are representative without needing a download.
"""

import argparse
import os
import statistics
import tempfile
import time
import warnings

import numpy as np

from ionex_reader import read_ionex

# name: (maps per day, dlat, dlon)
PRODUCTS = {
    "IGS final, 2 h, 2.5x5 deg": (13, 2.5, 5.0),
    "CODE final, 1 h, 2.5x5 deg": (25, 2.5, 5.0),
    "UPC rapid, 15 min, 2.5x5 deg": (97, 2.5, 5.0),
    "High-res, 1 h, 1x1 deg": (25, 1.0, 1.0),
}


def _rec(text, label):
    return f"{text:<60}{label}\n"


def make_file(path, n_maps, dlat, dlon, seed=0):
    rng = np.random.default_rng(seed)
    lats = np.arange(87.5, -87.5 - 1e-9, -dlat)
    lons = np.arange(-180.0, 180.0 + 1e-9, dlon)
    out = [
        _rec("     1.0            IONOSPHERE MAPS     GNSS", "IONEX VERSION / TYPE"),
        _rec(f"{'BENCH':<20}{'BENCHMARK':<20}{'01-JAN-24 00:00':<20}", "PGM / RUN BY / DATE"),
        _rec(f"{n_maps:6d}", "# OF MAPS IN FILE"),
        _rec("     2", "MAP DIMENSION"),
        _rec("   450.0 450.0   0.0", "HGT1 / HGT2 / DHGT"),
        _rec(f"    {lats[0]:6.1f}{lats[-1]:6.1f}{-dlat:6.1f}", "LAT1 / LAT2 / DLAT"),
        _rec(f"  {lons[0]:6.1f}{lons[-1]:6.1f}{dlon:6.1f}", "LON1 / LON2 / DLON"),
        _rec("    -1", "EXPONENT"),
        _rec("", "END OF HEADER"),
    ]
    step = 24 * 60 // (n_maps - 1)
    for kind, hi in (("TEC", 900), ("RMS", 90)):
        for i in range(n_maps):
            minutes = i * step
            h, m = divmod(minutes, 60)
            out.append(_rec(f"{i + 1:6d}", f"START OF {kind} MAP"))
            out.append(_rec(f"  2024     1     1{h:6d}{m:6d}     0", "EPOCH OF CURRENT MAP"))
            vals = rng.integers(0, hi, size=(lats.size, lons.size))
            for j, lat in enumerate(lats):
                out.append(_rec(f"  {lat:6.1f}{lons[0]:6.1f}{lons[-1]:6.1f}{dlon:6.1f} 450.0",
                                "LAT/LON1/LON2/DLON/H"))
                row = vals[j]
                for s in range(0, row.size, 16):
                    out.append("".join(f"{v:5d}" for v in row[s:s + 16]) + "\n")
            out.append(_rec(f"{i + 1:6d}", f"END OF {kind} MAP"))
    out.append(_rec("", "END OF FILE"))
    with open(path, "w") as f:
        f.write("".join(out))


def bench(path, repeats):
    times = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            read_ionex(path)
        times.append(time.perf_counter() - t0)
    return min(times), statistics.median(times)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("files", nargs="*", help="IONEX files to time instead of synthetic ones")
    ap.add_argument("-n", "--repeats", type=int, default=5)
    args = ap.parse_args()

    print(f"{'file':<34}{'size MB':>8}{'best ms':>10}{'median ms':>11}")
    with tempfile.TemporaryDirectory() as tmp:
        if args.files:
            items = [(os.path.basename(p), p) for p in args.files]
        else:
            items = []
            for k, (name, spec) in enumerate(PRODUCTS.items()):
                p = os.path.join(tmp, f"bench{k}.inx")
                make_file(p, *spec)
                items.append((name, p))
        for name, p in items:
            best, med = bench(p, args.repeats)
            size = os.path.getsize(p) / 1e6
            print(f"{name:<34}{size:8.1f}{best * 1e3:10.1f}{med * 1e3:11.1f}")


if __name__ == "__main__":
    main()
