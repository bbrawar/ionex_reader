"""Shared fixtures: build small synthetic IONEX files on the fly."""

import numpy as np
import pytest

LATS = np.array([10.0, 5.0, 0.0, -5.0, -10.0])
LONS = np.arange(-20.0, 20.0 + 1, 5.0)          # 9 points
EPOCHS = [(2024, 1, 1, 0, 0, 0), (2024, 1, 1, 12, 0, 0), (2024, 1, 1, 24, 0, 0)]


def _hdr(text, label):
    return f"{text:<60}{label}\n"


def _map_values(epoch_idx, kind):
    """Deterministic raw integer grid (n_lat, n_lon)."""
    base = 100 if kind == 'TEC' else 10
    vals = (base + 10 * epoch_idx
            + np.arange(LATS.size)[:, None] * 2
            + np.arange(LONS.size)[None, :]).astype(int)
    return vals


def _write_map(kind, idx, epoch, values, exponent=None):
    out = [_hdr(f"{idx:6d}", f"START OF {kind} MAP")]
    out.append(_hdr("".join(f"{v:6d}" for v in epoch), "EPOCH OF CURRENT MAP"))
    if exponent is not None:
        out.append(_hdr(f"{exponent:6d}", "EXPONENT"))
    for i, lat in enumerate(LATS):
        out.append(_hdr(f"  {lat:6.1f}{LONS[0]:6.1f}{LONS[-1]:6.1f}{5.0:6.1f}{450.0:6.1f}",
                        "LAT/LON1/LON2/DLON/H"))
        row = values[i]
        for start in range(0, row.size, 16):
            out.append("".join(f"{v:5d}" for v in row[start:start + 16]) + "\n")
    out.append(_hdr(f"{idx:6d}", f"END OF {kind} MAP"))
    return "".join(out)


def make_ionex(rms=True, header_exponent=-1, map_exponent=None, missing=None,
               bad_epoch_in_map=None, include_hgt=True):
    h = []
    h.append(_hdr("     1.0            IONOSPHERE MAPS     GPS", "IONEX VERSION / TYPE"))
    h.append(_hdr(f"{'TESTPGM':<20}{'TESTAGENCY':<20}{'01-JAN-24 00:00':<20}",
                  "PGM / RUN BY / DATE"))
    h.append(_hdr("  2024     1     1     0     0     0", "EPOCH OF FIRST MAP"))
    h.append(_hdr("  2024     1     2     0     0     0", "EPOCH OF LAST MAP"))
    h.append(_hdr(f"{len(EPOCHS):6d}", "# OF MAPS IN FILE"))
    h.append(_hdr("     2", "MAP DIMENSION"))
    if include_hgt:
        h.append(_hdr("   450.0 450.0   0.0", "HGT1 / HGT2 / DHGT"))
    h.append(_hdr(f"    {LATS[0]:6.1f}{LATS[-1]:6.1f}{-5.0:6.1f}", "LAT1 / LAT2 / DLAT"))
    h.append(_hdr(f"  {LONS[0]:6.1f}{LONS[-1]:6.1f}{5.0:6.1f}", "LON1 / LON2 / DLON"))
    h.append(_hdr(f"{header_exponent:6d}", "EXPONENT"))
    h.append(_hdr("", "END OF HEADER"))
    body = []
    for i, ep in enumerate(EPOCHS):
        vals = _map_values(i, 'TEC')
        if missing is not None:
            vals[missing] = 9999
        if bad_epoch_in_map == i:
            ep = (2024, 13, 99, 0, 0, 0)
        body.append(_write_map('TEC', i + 1, ep, vals, map_exponent))
    if rms:
        for i, ep in enumerate(EPOCHS):
            body.append(_write_map('RMS', i + 1, ep, _map_values(i, 'RMS'), map_exponent))
    body.append(_hdr("", "END OF FILE"))
    return "".join(h) + "".join(body)


@pytest.fixture
def ionex_file(tmp_path):
    def _make(name="test.24i", **kw):
        p = tmp_path / name
        p.write_text(make_ionex(**kw))
        return p
    return _make
