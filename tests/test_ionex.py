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
    fig, ax = plot_tec_map(ds.tec.isel(time=0), add_terminator=True, vmax=None)
    assert ax.images[0].origin == 'upper'
    fig, ax = plot_rms_map(ds.rms.isel(time=0))
    # ascending latitudes must flip the image origin
    fig, ax = plot_tec_map(ds.tec.isel(time=0).sortby('latitude'))
    assert ax.images[0].origin == 'lower'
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
