# -*- coding: utf-8 -*-
"""
Tests for dB conversion and GeoTIFF export

These tests only require GDAL and NumPy and can be run outside QGIS:
    pytest tests/test_db_export.py
"""
import os
import sys

import numpy as np
import pytest
from osgeo import gdal, osr

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.db_export import (  # noqa: E402
    convert_array_to_db,
    convert_raster_to_db,
    db_formula,
)
from core.exceptions import ConversionError, ExportError  # noqa: E402


def read_band(path, band=1):
    """Read a raster band into an array, keeping the dataset alive while reading"""
    dataset = gdal.Open(path)
    array = dataset.GetRasterBand(band).ReadAsArray()
    dataset = None
    return array


def write_raster(path, array, nodata=None, epsg=4326, bands=1):
    """Create a single or multi band GeoTIFF from an array"""
    driver = gdal.GetDriverByName('GTiff')
    dataset = driver.Create(path, array.shape[1], array.shape[0], bands, gdal.GDT_Float32)
    dataset.SetGeoTransform((10.0, 0.001, 0.0, 50.0, 0.0, -0.001))

    srs = osr.SpatialReference()
    srs.ImportFromEPSG(epsg)
    dataset.SetProjection(srs.ExportToWkt())

    for band_index in range(1, bands + 1):
        band = dataset.GetRasterBand(band_index)
        if nodata is not None:
            band.SetNoDataValue(nodata)
        band.WriteArray(array * band_index)

    dataset = None
    return path


def test_db_formula_rejects_non_convertible_types():
    assert db_formula('amplitude') == '20 * log10(amplitude)'
    assert db_formula('intensity') == '10 * log10(intensity)'

    with pytest.raises(ConversionError):
        db_formula('db')
    with pytest.raises(ConversionError):
        db_formula('unknown')


def test_convert_array_uses_amplitude_and_intensity_formulas():
    data = np.array([[1.0, 10.0, 100.0]], dtype=np.float32)

    amplitude, _ = convert_array_to_db(data, 'amplitude')
    np.testing.assert_allclose(amplitude, [[0.0, 20.0, 40.0]], atol=1e-4)

    intensity, _ = convert_array_to_db(data, 'intensity')
    np.testing.assert_allclose(intensity, [[0.0, 10.0, 20.0]], atol=1e-4)


def test_convert_array_clamps_zeros_and_preserves_nodata():
    data = np.array([[0.0, 1.0, -5.0, 9999.0]], dtype=np.float32)

    output, info = convert_array_to_db(data, 'amplitude', nodata_value=9999.0, min_threshold=1e-10)

    assert output[0, 3] == pytest.approx(9999.0)
    assert output[0, 0] == pytest.approx(20.0 * np.log10(1e-10), rel=1e-5)
    assert info['valid_pixels'] == 3
    assert info['nodata_pixels'] == 1
    assert info['zero_values'] == 1
    assert info['negative_values'] == 1
    assert info['thresholded_values'] == 2


def test_convert_array_rejects_all_nodata():
    data = np.full((2, 2), -9999.0, dtype=np.float32)

    with pytest.raises(ConversionError):
        convert_array_to_db(data, 'amplitude', nodata_value=-9999.0)


def test_convert_raster_writes_georeferenced_geotiff(tmp_path):
    values = np.linspace(1.0, 1000.0, 64 * 32, dtype=np.float32).reshape(64, 32)
    source = write_raster(str(tmp_path / 'src.tif'), values)
    output = str(tmp_path / 'out.tif')

    progress = []
    info = convert_raster_to_db(
        source,
        output,
        'amplitude',
        block_rows=16,
        progress_callback=progress.append
    )

    assert os.path.exists(output)
    assert info['canceled'] is False
    assert info['valid_pixels'] == values.size
    assert progress[-1] == pytest.approx(100.0)

    dataset = gdal.Open(output)
    result = dataset.GetRasterBand(1).ReadAsArray()

    assert dataset.GetGeoTransform() == pytest.approx((10.0, 0.001, 0.0, 50.0, 0.0, -0.001))
    assert dataset.GetSpatialRef().GetAuthorityCode(None) == '4326'
    assert dataset.GetRasterBand(1).GetNoDataValue() == pytest.approx(-9999.0)
    np.testing.assert_allclose(result, 20.0 * np.log10(values), rtol=1e-5)
    assert info['output_min'] == pytest.approx(float(result.min()), abs=1e-4)
    assert info['output_max'] == pytest.approx(float(result.max()), abs=1e-4)
    assert info['output_mean'] == pytest.approx(float(result.mean()), abs=1e-3)

    dataset = None


def test_convert_raster_preserves_nodata_pixels(tmp_path):
    values = np.full((8, 8), 100.0, dtype=np.float32)
    values[0, :] = -9999.0
    source = write_raster(str(tmp_path / 'src.tif'), values, nodata=-9999.0)
    output = str(tmp_path / 'out.tif')

    info = convert_raster_to_db(source, output, 'intensity', block_rows=4)

    result = read_band(output)
    assert np.all(result[0, :] == -9999.0)
    np.testing.assert_allclose(result[1:, :], 20.0, rtol=1e-5)
    assert info['nodata_pixels'] == 8


def test_convert_raster_reads_requested_band(tmp_path):
    values = np.full((4, 4), 10.0, dtype=np.float32)
    source = write_raster(str(tmp_path / 'src.tif'), values, bands=2)
    output = str(tmp_path / 'out.tif')

    convert_raster_to_db(source, output, 'amplitude', band=2)

    result = read_band(output)
    np.testing.assert_allclose(result, 20.0 * np.log10(20.0), rtol=1e-5)


def test_convert_raster_rejects_invalid_band(tmp_path):
    source = write_raster(str(tmp_path / 'src.tif'), np.ones((4, 4), dtype=np.float32))
    output = str(tmp_path / 'out.tif')

    with pytest.raises(ExportError):
        convert_raster_to_db(source, output, 'amplitude', band=3)

    assert not os.path.exists(output)


def test_convert_raster_removes_output_when_canceled(tmp_path):
    source = write_raster(str(tmp_path / 'src.tif'), np.ones((32, 8), dtype=np.float32))
    output = str(tmp_path / 'out.tif')

    calls = []

    def is_canceled():
        calls.append(len(calls))
        return len(calls) > 1

    info = convert_raster_to_db(source, output, 'amplitude', block_rows=8, is_canceled=is_canceled)

    assert info == {'canceled': True}
    assert not os.path.exists(output)
