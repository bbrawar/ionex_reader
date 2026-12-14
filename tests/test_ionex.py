import warnings
from datetime import datetime

import numpy as np
import pytest

import ionex_reader
from ionex_reader import (
    get_epoch, get_exponent, get_grid, get_metadata, parse_map, read_ionex,
)
from conftest import LATS, LONS, make_ionex


def test_version_exposed():
    assert isinstance(ionex_reader.__version__, str)


def test_read_basic(ionex_file):
    ds = read_ionex(ionex_file())
    assert dict(ds.sizes) == {'time': 3, 'latitude': LATS.size, 'longitude': LONS.size}
    np.testing.assert_allclose(ds.latitude, LATS)
    np.testing.assert_allclose(ds.longitude, LONS)
    # raw 100 at (0,0) of first map, exponent -1 -> 10.0 TECU
    assert ds.tec.values[0, 0, 0] == pytest.approx(10.0)
    assert ds.rms.values[0, 0, 0] == pytest.approx(1.0)
    assert ds.tec.attrs['units'] == 'TECU'


def test_epoch_24h_rolls_to_next_day(ionex_file):
    ds = read_ionex(ionex_file())
    assert ds.time.values[-1] == np.datetime64('2024-01-02T00:00:00')


def test_header_exponent_is_used(ionex_file):
    ds = read_ionex(ionex_file(header_exponent=-2))
    assert ds.tec.values[0, 0, 0] == pytest.approx(1.0)


def test_per_map_exponent_overrides_header(ionex_file):
    ds = read_ionex(ionex_file(header_exponent=-1, map_exponent=0))
    assert ds.tec.values[0, 0, 0] == pytest.approx(100.0)


def test_missing_value_becomes_nan(ionex_file):
    ds = read_ionex(ionex_file(missing=(1, 2)))
    assert np.isnan(ds.tec.values[:, 1, 2]).all()
    assert not np.isnan(ds.tec.values[:, 0, 0]).any()


def test_malformed_block_keeps_epochs_aligned(ionex_file):
    with pytest.warns(UserWarning, match='Skipping malformed TEC block'):
        ds = read_ionex(ionex_file(bad_epoch_in_map=1))
    assert ds.sizes['time'] == 2
    # 3rd map (raw 120 -> 12.0) must stay on its own epoch, with its own RMS
    assert ds.time.values[1] == np.datetime64('2024-01-02T00:00:00')
    assert ds.tec.values[1, 0, 0] == pytest.approx(12.0)
    assert ds.rms.values[1, 0, 0] == pytest.approx(3.0)


def test_no_rms_maps(ionex_file):
    with pytest.warns(UserWarning, match='no RMS maps'):
        ds = read_ionex(ionex_file(rms=False))
    assert np.isnan(ds.rms.values).all()


def test_metadata(ionex_file):
    ds = read_ionex(ionex_file(), read_metadata=True)
    assert ds.attrs['ionex_version'] == '1.0'
    assert ds.attrs['run_by'] == 'TESTAGENCY'


def test_get_grid_without_hgt_record():
    header = make_ionex(include_hgt=False)
    lats, lons, heights = get_grid(header.split('END OF HEADER')[0])
    np.testing.assert_allclose(lats, LATS)
    assert np.isnan(heights).all()


def test_get_grid_requires_lat_record():
    with pytest.raises(ValueError):
        get_grid('nothing here')


def test_low_level_parsers():
    block = make_ionex().split('START OF TEC MAP')[1]
    assert get_epoch(block) == datetime(2024, 1, 1)
    arr = parse_map(block)
    assert arr.shape == (LATS.size, LONS.size)
    assert get_exponent('    -3' + ' ' * 54 + 'EXPONENT\n') == -3
    assert get_exponent('no record') == -1


def test_get_metadata_handles_spaces_in_agency():
    line = f"{'PGM':<20}{'NASA JPL':<20}{'01-JAN-24':<20}PGM / RUN BY / DATE\n"
    assert get_metadata(line)['run_by'] == 'NASA JPL'


def test_no_tec_maps_raises(tmp_path):
    p = tmp_path / 'empty.24i'
    text = make_ionex()
    p.write_text(text[:text.index('END OF HEADER')] + 'END OF HEADER\n')
    with pytest.raises(ValueError):
        read_ionex(p)


def test_plots_return_fig_ax(ionex_file):
    matplotlib = pytest.importorskip('matplotlib')
    matplotlib.use('Agg')
    from ionex_reader import plot_rms_map, plot_tec_map, plot_time_series
    import matplotlib.pyplot as plt

    ds = read_ionex(ionex_file())
    from matplotlib.collections import QuadMesh

    def mesh_of(ax):
        return next(c for c in ax.collections if isinstance(c, QuadMesh))

    tec0 = ds.tec.isel(time=0)
    fig, ax = plot_tec_map(tec0, add_terminator=True, vmax=None)
    np.testing.assert_allclose(np.asarray(mesh_of(ax).get_array()).ravel(), tec0.values.ravel())
    fig, ax = plot_rms_map(ds.rms.isel(time=0))
    # ascending latitudes are drawn with their own coordinates (no flip)
    asc = tec0.sortby('latitude')
    fig, ax = plot_tec_map(asc)
    np.testing.assert_allclose(np.asarray(mesh_of(ax).get_array()).ravel(), asc.values.ravel())
    fig, ax = plot_tec_map(ds.tec.isel(time=0).values)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        fig, ax = plot_time_series(ds, lat=1.0, lon=1.0)
    plt.close('all')


def test_negative_and_truncated_values():
    block = make_ionex().split('START OF TEC MAP')[1]
    neg = block.replace('  100  101', ' -100  101', 1)
    assert parse_map(neg)[0, 0] == pytest.approx(-10.0)
    with pytest.raises(ValueError, match='inconsistent'):
        parse_map(block.replace('  100  101', '  100', 1))
    with pytest.raises(ValueError):
        parse_map(block.replace('  100  101', '  1x0  101', 1))


def test_read_gzip(tmp_path):
    import gzip
    p = tmp_path / 'test.INX.gz'
    p.write_bytes(gzip.compress(make_ionex().encode()))
    ds = read_ionex(p)
    assert ds.sizes['time'] == 3
    assert ds.tec.values[0, 0, 0] == pytest.approx(10.0)


def test_read_truncated_gzip(tmp_path):
    import gzip
    text = make_ionex().encode()
    p = tmp_path / 'cut.INX.gz'
    # keep the header and all TEC maps, cut inside the RMS section
    cut = text.index(b'START OF RMS MAP') + 200
    full = gzip.compress(text)
    # find a compressed prefix that inflates past the cut point
    import zlib
    for n in range(100, len(full), 50):
        d = zlib.decompressobj(16 + zlib.MAX_WBITS)
        if len(d.decompress(full[:n])) > cut:
            break
    p.write_bytes(full[:n])
    with pytest.warns(UserWarning, match='truncated gzip'):
        ds = read_ionex(p)
    assert ds.sizes['time'] == 3
    assert not np.isnan(ds.tec.values).any()


def test_unix_compress_is_reported(tmp_path):
    p = tmp_path / 'x.Z'
    p.write_bytes(b'\x1f\x9d\x90' + b'\x00' * 20)
    with pytest.raises(ValueError, match='Unix-compressed'):
        read_ionex(p)
