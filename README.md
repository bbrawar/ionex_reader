# ionex_reader

[![PyPI](https://img.shields.io/pypi/v/ionex_reader.svg)](https://pypi.org/project/ionex_reader/)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Tests](https://github.com/bbrawar/ionex_reader/actions/workflows/python-package.yml/badge.svg)](https://github.com/bbrawar/ionex_reader/actions/workflows/python-package.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)


[![Architecture diagram](https://gitdiagram.com/diagram-badge.svg)](https://gitdiagram.com/bbrawar/ionex_reader?utm_source=readme&utm_medium=badge)

**Read, process and visualise IONEX ionospheric Total Electron Content (TEC) maps as [xarray](https://docs.xarray.dev/) Datasets.**

IONEX (IONosphere map EXchange format) is the standard format in which IGS analysis centres (CODE, JPL, ESA, UPC, CAS, WHU, the IGS combined product, …) distribute global maps of vertical TEC. `ionex_reader` turns one of these text files into a labelled `xarray.Dataset` in a single call, and gives you publication-ready maps and time-series plots on top.

```python
from ionex_reader import read_ionex, plot_tec_map

ds = read_ionex("igsg0010.24i")
plot_tec_map(ds.tec.isel(time=6), add_terminator=True)
```

---

## Contents

- [Features](#features)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Example notebook](#example-notebook)
- [The returned Dataset](#the-returned-dataset)
- [Plotting](#plotting)
- [API reference](#api-reference)
- [Getting IONEX files](#getting-ionex-files)
- [Performance](#performance)
- [Development](#development)
- [Releasing to PyPI](#releasing-to-pypi)
- [Changelog](#changelog)
- [Citing, author and license](#citing-author-and-license)

---

## Features

- **One-call reader** — `read_ionex()` returns TEC and RMS maps as an `xr.Dataset` with `time`, `latitude` and `longitude` coordinates.
- **Spec-aware parsing** — the lat/lon grid is read from the file header (`LAT1 / LAT2 / DLAT`, `LON1 / LON2 / DLON`), the `EXPONENT` scaling record is honoured (header default and per-map override), and the `9999` "no value" marker becomes `NaN`.
- **Works with any analysis centre** — 5° × 2.5° JPL/IGS grids, 2.5° CODE/ESA grids, and anything else that follows the format.
- **Robust to imperfect files** — malformed map blocks are skipped with a warning without shifting the remaining maps onto the wrong epochs; RMS maps are matched to TEC maps by epoch; files without RMS maps get an all-`NaN` `rms` variable.
- **Plots that return `(fig, ax)`** — global VTEC / RMS maps on Cartopy, with optional
  - day/night **solar terminator** and night shading (pure numpy, no extra dependency),
  - **geomagnetic latitude** lines with the magnetic equator and ±30° (EIA) highlighted (optional `geomag` package).
- **Time series** of TEC or RMS at any location (snapped to the nearest grid point).
- **Reads `.gz` directly** — no need to decompress; truncated downloads are read up to the break, with a warning.
- **Fast** — a real 15-minute UPC file (97 maps, 6.3 MB) reads in under 60 ms (see [Performance](#performance)).
- **Low-level parsers** exposed for custom pipelines.

---

## Installation

```bash
pip install ionex_reader
```

With the optional geomagnetic-latitude overlay:

```bash
pip install "ionex_reader[geomag]"
```

Requirements: Python ≥ 3.10, `numpy` (1.21+ or 2.x), `xarray`, `pandas`, `matplotlib`, `cartopy`.
Cartopy ships binary wheels for all major platforms; if `pip` has to build it from source, install it first with `conda install -c conda-forge cartopy`.

Development version:

```bash
git clone https://github.com/bbrawar/ionex_reader.git
cd ionex_reader
pip install -e ".[dev]"
```

---

## Quick start

```python
import matplotlib.pyplot as plt
from ionex_reader import read_ionex, plot_tec_map, plot_rms_map, plot_time_series

# 1. Read an IONEX file (plain or .gz)
ds = read_ionex("igsg0010.24i", read_metadata=True)
print(ds)
# <xarray.Dataset>
# Dimensions:    (time: 13, latitude: 71, longitude: 73)
# Coordinates:
#   * time       (time) datetime64[ns] 2024-01-01 ... 2024-01-02
#   * latitude   (latitude) float64 87.5 85.0 82.5 ... -82.5 -85.0 -87.5
#   * longitude  (longitude) float64 -180.0 -175.0 ... 175.0 180.0
# Data variables:
#     tec        (time, latitude, longitude) float64 ...
#     rms        (time, latitude, longitude) float64 ...

# 2. Use normal xarray operations
daily_mean = ds.tec.mean("time")
noon_tec   = ds.tec.sel(time="2024-01-01T12:00")
india      = ds.tec.sel(latitude=slice(40, 5), longitude=slice(65, 100))
point      = ds.tec.sel(latitude=22.5, longitude=75, method="nearest")

# 3. Plot
plot_tec_map(ds.tec.isel(time=6), add_terminator=True)
plot_rms_map(ds.rms.isel(time=6))
plot_time_series(ds, lat=22.5, lon=75.5)
plt.show()

# 4. Save for later
ds.to_netcdf("igsg0010_2024.nc")
```

> **Note:** latitudes are stored north → south, as in the file. When slicing with `sel`, give the latitude bounds high-to-low (`slice(40, 5)`), or call `ds.sortby("latitude")` first.

---

## Example notebook

[`examples/ionex_reader_examples.ipynb`](examples/ionex_reader_examples.ipynb) runs every example in this README on a real file, with the outputs saved, so you can read it on GitHub without running anything. It covers reading, xarray selection, TEC/RMS maps, the terminator, geomagnetic lines, time series, the low-level helpers, combining days and NetCDF export.

The sample file is [`examples/data/UPC0OPSRAP_20260190000_01D_15M_GIM.INX.gz`](examples/data): the UPC rapid global ionosphere map for 19 January 2026, a disturbed day with TEC up to 166 TECU, with 15-minute maps on a 2.5° × 5° grid (1.3 MB gzipped). It is only in the GitHub repository, not in the PyPI package.

```bash
git clone https://github.com/bbrawar/ionex_reader.git
cd ionex_reader/examples
pip install "ionex_reader[geomag]" jupyter
jupyter notebook ionex_reader_examples.ipynb
```

---

## The returned Dataset

| Name | Kind | Dims | Units | Description |
|------|------|------|-------|-------------|
| `tec` | variable | `(time, latitude, longitude)` | TECU | Vertical Total Electron Content |
| `rms` | variable | `(time, latitude, longitude)` | TECU | RMS error of VTEC (all-`NaN` if the file has no RMS maps) |
| `time` | coordinate | `(time,)` | UTC | Map epochs (`24:00:00` is converted to 00:00 the next day) |
| `latitude` | coordinate | `(latitude,)` | degrees | From `LAT1 / LAT2 / DLAT` |
| `longitude` | coordinate | `(longitude,)` | degrees | From `LON1 / LON2 / DLON` |

1 TECU = 10¹⁶ electrons m⁻². Missing grid points are `NaN`.

Attributes: `ionex_reader_version` always; `ionex_version` and `run_by` (producing agency) when `read_metadata=True`.

---

## Plotting

All plot functions return `(fig, ax)` so you can add titles, save, or draw more on top.

```python
# Basic map; let the colour scale follow the data (useful at solar maximum)
fig, ax = plot_tec_map(ds.tec.isel(time=6), vmax=None, cmap="turbo")
fig.savefig("tec.png", dpi=200)

# Day/night terminator (epoch taken from the DataArray)
plot_tec_map(ds.tec.isel(time=6), add_terminator=True,
             terminator_kw=dict(night_alpha=0.35, line_color="yellow"))

# Geomagnetic latitude lines (pip install "ionex_reader[geomag]")
plot_tec_map(ds.tec.isel(time=6), add_geomagnetic_lines=True,
             geomag_kw=dict(step_deg=10, line_color="tomato"))

# A plain numpy array works too; supply the epoch for the terminator
from datetime import datetime
plot_tec_map(ds.tec.isel(time=0).values, add_terminator=True,
             terminator_dt=datetime(2024, 1, 1, 0, 0))
```

**`terminator_kw` options**

| Key | Default | Description |
|-----|---------|-------------|
| `line_color` | `'white'` | Terminator line colour |
| `line_width` | `1.5` | Terminator line width |
| `night_color` | `'navy'` | Night-side fill colour |
| `night_alpha` | `0.25` | Night-side opacity (0–1) |
| `show_night_shade` | `True` | Shade the night hemisphere |

**`geomag_kw` options**

| Key | Default | Description |
|-----|---------|-------------|
| `step_deg` | `10` | Spacing between lines (magnetic degrees) |
| `highlight_lats` | `(-30, 0, 30)` | Lines drawn thicker and solid |
| `label_lats` | `(-60, -30, 0, 30, 60)` | Lines annotated with a label |
| `line_color` | `'red'` | Colour of all lines |
| `line_alpha` | `0.65` | Opacity of regular lines |
| `line_width` | `0.8` | Width of regular lines |
| `highlight_width` | `1.6` | Width of highlighted lines |

---

## API reference

### Reading

#### `read_ionex(filename, read_metadata=False) -> xr.Dataset`

Read an IONEX file, plain text or gzip-compressed (`.gz`, detected from the file contents). `filename` may be a `str` or `pathlib.Path`. A truncated `.gz` file is read as far as it goes, with a `UserWarning`; incomplete maps at the end are skipped (their RMS becomes `NaN`). Unix `.Z` files must be decompressed first.
`read_metadata=True` adds `ionex_version` and `run_by` to `ds.attrs`.
Raises `ValueError` if the file has no valid TEC maps or no grid records. Malformed map blocks and missing RMS maps produce a `UserWarning`.

### Plotting

#### `plot_tec_map(tecmap, vmin=0, vmax=100, cmap='viridis', add_geomagnetic_lines=False, geomag_kw=None, add_terminator=False, terminator_dt=None, terminator_kw=None) -> (fig, ax)`

Global VTEC map on a Cartopy PlateCarree axes. `tecmap` is a 2-D `xr.DataArray` (recommended; grid and epoch are inferred) or a numpy array (assumed global, north → south).

#### `plot_rms_map(rmsmap, vmin=0, vmax=10, cmap='plasma', ...) -> (fig, ax)`

Same options as `plot_tec_map`, for RMS maps.

#### `plot_time_series(ds, lat, lon, variable='tec') -> (fig, ax)`

TEC (or `'rms'`) versus time at the grid point nearest to `(lat, lon)`; warns when the point is snapped.

### Header and low-level helpers

| Function | Returns | Description |
|----------|---------|-------------|
| `get_grid(header)` | `(lats, lons, heights)` | Grid arrays from the header text |
| `get_metadata(header)` | `dict` | `ionex_version`, `run_by` |
| `get_exponent(text, default=-1)` | `int` | First `EXPONENT` record in a header or map block |
| `get_epoch(block)` | `datetime` | `EPOCH OF CURRENT MAP` of one map block |
| `parse_map(block, exponent=None)` | `np.ndarray` | One TEC map block → `(n_lat, n_lon)` in TECU |
| `parse_rms_map(block, exponent=None)` | `np.ndarray` | One RMS map block → `(n_lat, n_lon)` in TECU |

```python
from ionex_reader import get_grid, get_exponent, get_epoch, parse_map

text   = open("igsg0010.24i").read()
header = text.split("END OF HEADER")[0]
lats, lons, heights = get_grid(header)

block = text.split("START OF TEC MAP")[1]          # first map
tec   = parse_map(block, get_exponent(header))      # (n_lat, n_lon), TECU
print(get_epoch(block), tec.shape)
```

---

## Getting IONEX files

Daily global maps are published by the IGS and its analysis centres, for example:

- [NASA CDDIS](https://cddis.nasa.gov/archive/gnss/products/ionex/) (free Earthdata login required)
- [BKG](https://igs.bkg.bund.de/root_ftp/IGS/products/ionosphere/)
- [JPL](https://sideshow.jpl.nasa.gov/pub/iono_daily/IONEX_rapid/)

Names follow the legacy pattern `cccgDDD0.YYi` (`ccc` = centre, `DDD` = day of year, `YY` = year), e.g. `igsg0010.24i`, or the long form `IGS0OPSFIN_20240010000_01D_02H_GIM.INX`. Current files are gzip-compressed (`.INX.gz`) and can be passed to `read_ionex()` as they are. Older files use Unix compress (`.Z`); decompress those first:

```bash
gzip -d igsg0010.24i.Z
```

Each daily file contains the midnight map at both ends (00:00 and 24:00), so when you combine days drop the duplicate:

```python
import glob, xarray as xr
ds = xr.concat([read_ionex(f) for f in sorted(glob.glob("UPC0OPSRAP_2026*_GIM.INX.gz"))], dim="time")
ds = ds.drop_duplicates("time")
```

---

## Performance

`read_ionex()` makes one pass over each map with plain string operations and converts all values of a map with a single numpy call.

**Real data** — 28 daily UPC rapid files (`UPC0OPSRAP_2026001…031`, 15-minute maps, 97 TEC + 97 RMS maps on a 2.5° × 5° grid, 6.3 MB uncompressed / 1.3 MB gzipped), Python 3.13, median per file:

| Version | Plain `.INX` | `.INX.gz` |
|---------|-------------:|----------:|
| v0.3.0 | 845 ms | not supported |
| v0.3.1 | 57 ms | 66 ms |

A whole month (28 `.gz` files) reads in about 1.7 s. Results are identical to the previous parser on every file.

**Synthetic layouts** — `python benchmarks/bench_read.py` (best of 5):

| Product layout | File size | v0.3.0 | v0.3.1 | Speed-up |
|----------------|----------:|-------:|-------:|---------:|
| IGS final, 2 h, 2.5° × 5° (13 maps) | 0.8 MB | 103 ms | 6.5 ms | 16× |
| CODE final, 1 h, 2.5° × 5° (25 maps) | 1.6 MB | 204 ms | 11 ms | 19× |
| UPC rapid, 15 min, 2.5° × 5° (97 maps) | 6.3 MB | 806 ms | 44 ms | 18× |
| 1 h, 1° × 1° (25 maps) | 16.8 MB | 2.48 s | 176 ms | 14× |

Time your own files (plain or `.gz`) with `python benchmarks/bench_read.py path/to/*.INX.gz`.

Background notes on IONEX products and analysis centres are in [docs/ionex_background.md](docs/ionex_background.md).

---

## Development

```bash
pip install -e ".[dev]"
pytest                      # tests use small synthetic IONEX files, no downloads
python -m build             # build sdist + wheel into dist/
twine check --strict dist/*
```

CI (`.github/workflows/python-package.yml`) runs the tests on Python 3.10–3.13 and checks that the package builds.

Bug reports and pull requests are welcome at [github.com/bbrawar/ionex_reader/issues](https://github.com/bbrawar/ionex_reader/issues). If a file fails to parse, please attach it (or say where it can be downloaded).

---

## Releasing to PyPI

Releases are uploaded by `.github/workflows/publish.yml` using PyPI [Trusted Publishing](https://docs.pypi.org/trusted-publishers/), so no API token is stored anywhere.

**One-time setup**

1. Create accounts on [TestPyPI](https://test.pypi.org/account/register/) and [PyPI](https://pypi.org/account/register/) and enable 2FA.
2. On each site open *Your account → Publishing → Add a new pending publisher* and enter: owner `bbrawar`, repository `ionex_reader`, workflow `publish.yml`, environment `testpypi` (on TestPyPI) or `pypi` (on PyPI).
3. In this repository create the environments `testpypi` and `pypi` under *Settings → Environments*.

**Each release**

1. Bump `__version__` in `ionex_reader/ionex.py` and add a changelog entry below.
2. *Actions → Publish to PyPI → Run workflow* with target `testpypi`, then test the upload:
   ```bash
   pip install -i https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ ionex_reader
   ```
3. Create a GitHub Release with tag `vX.Y.Z`. Publishing the release uploads to PyPI.

---

## Changelog

### v0.3.1
- **Fix** — the `EXPONENT` record (header default and per-map override) is applied; values were always scaled by 0.1 before
- **Fix** — the `9999` "no value" marker becomes `NaN` instead of 999.9 TECU
- **Fix** — a malformed map block no longer shifts TEC values onto the wrong epoch; RMS maps are matched to TEC maps by epoch
- **Fix** — `get_grid()` no longer crashes when `HGT1 / HGT2 / DHGT` is missing
- **Fix** — `run_by` is read from its fixed columns (agency names containing spaces work)
- **Fix** — maps are drawn with `pcolormesh`: global 2.5° × 5° maps no longer fail with `ImportError` when scipy/pykdtree is missing, and ascending latitude grids are not flipped; `vmin` / `vmax` / `cmap` added so TEC above 100 TECU is not clipped
- **Fix** — `pyproject.toml` was invalid (`python -m build` failed); packaging is now `pyproject.toml`-only, SPDX license, `numpy<2` pin removed
- **Performance** — `read_ionex()` is 14–19× faster (845 → 57 ms on a real UPC 15-min file) (regex-free map parsing, one integer conversion per map); benchmark script in `benchmarks/`
- **Cleanup** — removed the obsolete `ionex_reader_old/` scripts and the duplicate `requirements.txt`; IONEX background notes moved to `docs/`
- **Feature** — `read_ionex()` reads `.gz` files directly, including truncated downloads
- **Feature** — `get_exponent()` public helper
- **Docs** — example notebook with saved outputs and a sample UPC file in `examples/`
- **Fix** — geomagnetic lines now reach the dateline; `plot_time_series` no longer emits an xarray `FutureWarning`
- **Tests / CI** — real test suite with synthetic IONEX files; CI on Python 3.10–3.13 with a build check; Trusted-Publishing release workflow

### v0.3.0
- **Fix** — lat/lon grid parsed from the file header instead of hardcoded
- **Fix** — files with no RMS maps no longer crash
- **Fix** — header-only parsing for `get_metadata` and `get_grid`
- **Fix** — correct `geomag` import path and dip-angle based geomagnetic latitude; `GeoMag` created once per plot
- **Feature** — day/night terminator overlay, geomagnetic latitude lines, `get_grid()` helper, all plots return `(fig, ax)`, `read_metadata=False` default

### v0.2.x
- Intermediate bug fixes (see git log)

### v0.1.0
- Initial release

---

## Citing, author and license

If `ionex_reader` helps your research, please cite the repository: Brawar, B., *ionex_reader: a Python reader for IONEX TEC maps*, https://github.com/bbrawar/ionex_reader.

**Author:** Bhuvnesh Brawar — IIT Indore, Space Technology & Radio Cosmology Group · bbrawar@gmail.com

Released under the [MIT License](LICENSE).
