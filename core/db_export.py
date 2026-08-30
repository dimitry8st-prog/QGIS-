# -*- coding: utf-8 -*-
"""
Block-wise dB conversion and GeoTIFF export

This module depends only on GDAL and NumPy so that the conversion logic can be
used and tested outside of a running QGIS instance.
"""
import os
from typing import Any, Callable, Dict, Optional, Tuple

import numpy as np
from osgeo import gdal

from .exceptions import ConversionError, ExportError

AMPLITUDE = 'amplitude'
INTENSITY = 'intensity'
DB = 'db'

#: Multiplier of log10 for each convertible data type
DB_FACTORS = {
    AMPLITUDE: 20.0,
    INTENSITY: 10.0,
}

DEFAULT_NODATA = -9999.0
DEFAULT_BLOCK_ROWS = 512
DEFAULT_CREATION_OPTIONS = ['COMPRESS=LZW', 'TILED=YES', 'BIGTIFF=IF_SAFER', 'PREDICTOR=3']


def db_formula(data_type: str) -> str:
    """Return a human readable conversion formula

    Args:
        data_type: 'amplitude' or 'intensity'

    Returns:
        Formula description

    Raises:
        ConversionError: If the data type cannot be converted
    """
    if data_type == DB:
        raise ConversionError('Data is already in dB. Cannot convert again.')
    if data_type not in DB_FACTORS:
        raise ConversionError(
            f'Cannot convert {data_type} to dB. '
            f'Only {AMPLITUDE} and {INTENSITY} are supported.'
        )
    return f'{DB_FACTORS[data_type]:.0f} * log10({data_type})'


def convert_array_to_db(
    data: np.ndarray,
    data_type: str,
    nodata_value: Optional[float] = None,
    min_threshold: float = 1e-10,
    nodata_output: Optional[float] = None,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Convert an array of SAR values to dB

    Args:
        data: Input data array
        data_type: 'amplitude' or 'intensity'
        nodata_value: NoData value of the input data
        min_threshold: Values at or below this threshold are clamped to it
        nodata_output: Value written for NoData pixels (defaults to
            nodata_value, or NaN when the input has no NoData value)

    Returns:
        Tuple of (converted data as float32, conversion statistics)

    Raises:
        ConversionError: If the data type is not convertible or no valid data
    """
    formula = db_formula(data_type)
    factor = DB_FACTORS[data_type]

    if nodata_output is None:
        nodata_output = nodata_value if nodata_value is not None else np.nan

    output = np.full(data.shape, nodata_output, dtype=np.float32)

    if nodata_value is not None:
        valid_mask = (data != nodata_value) & np.isfinite(data)
    else:
        valid_mask = np.isfinite(data)

    valid_data = data[valid_mask]
    if valid_data.size == 0:
        raise ConversionError('No valid data to convert')

    thresholded = np.where(valid_data > min_threshold, valid_data, min_threshold)
    converted = factor * np.log10(thresholded.astype(np.float64))
    output[valid_mask] = converted.astype(np.float32)

    info = {
        'source_type': data_type,
        'formula': formula,
        'min_threshold': min_threshold,
        'total_pixels': int(data.size),
        'valid_pixels': int(valid_data.size),
        'nodata_pixels': int(data.size - valid_data.size),
        'zero_values': int(np.sum(valid_data == 0)),
        'negative_values': int(np.sum(valid_data < 0)),
        'positive_values': int(np.sum(valid_data > 0)),
        'thresholded_values': int(np.sum(valid_data <= min_threshold)),
        'output_min': float(np.min(converted)),
        'output_max': float(np.max(converted)),
        'output_mean': float(np.mean(converted)),
    }
    return output, info


class _StatsAccumulator:
    """Accumulate conversion statistics across raster blocks"""

    def __init__(self):
        self.total_pixels = 0
        self.valid_pixels = 0
        self.zero_values = 0
        self.negative_values = 0
        self.positive_values = 0
        self.thresholded_values = 0
        self.output_min = None
        self.output_max = None
        self._output_sum = 0.0

    def add(self, info: Dict[str, Any]):
        self.total_pixels += info['total_pixels']
        self.valid_pixels += info['valid_pixels']
        self.zero_values += info['zero_values']
        self.negative_values += info['negative_values']
        self.positive_values += info['positive_values']
        self.thresholded_values += info['thresholded_values']
        self._output_sum += info['output_mean'] * info['valid_pixels']

        if self.output_min is None or info['output_min'] < self.output_min:
            self.output_min = info['output_min']
        if self.output_max is None or info['output_max'] > self.output_max:
            self.output_max = info['output_max']

    def as_dict(self) -> Dict[str, Any]:
        return {
            'total_pixels': self.total_pixels,
            'valid_pixels': self.valid_pixels,
            'nodata_pixels': self.total_pixels - self.valid_pixels,
            'zero_values': self.zero_values,
            'negative_values': self.negative_values,
            'positive_values': self.positive_values,
            'thresholded_values': self.thresholded_values,
            'output_min': self.output_min,
            'output_max': self.output_max,
            'output_mean': self._output_sum / self.valid_pixels if self.valid_pixels else None,
        }


def convert_raster_to_db(
    input_path: str,
    output_path: str,
    data_type: str,
    band: int = 1,
    min_threshold: float = 1e-10,
    nodata_output: float = DEFAULT_NODATA,
    block_rows: int = DEFAULT_BLOCK_ROWS,
    creation_options: Optional[list] = None,
    progress_callback: Optional[Callable[[float], None]] = None,
    is_canceled: Optional[Callable[[], bool]] = None,
) -> Dict[str, Any]:
    """Convert a SAR raster band to dB and write it as a GeoTIFF

    The raster is processed in horizontal stripes so that scenes larger than
    available memory can be converted.

    Args:
        input_path: Path to the source raster
        output_path: Path of the GeoTIFF to create
        data_type: 'amplitude' or 'intensity'
        band: Band number to convert (1-based)
        min_threshold: Values at or below this threshold are clamped to it
        nodata_output: NoData value written to the output
        block_rows: Number of raster rows processed at a time
        progress_callback: Called with progress in percent
        is_canceled: Called between blocks; conversion aborts when it returns True

    Returns:
        Conversion statistics, including 'canceled' when aborted

    Raises:
        ConversionError: If the data type is not convertible
        ExportError: If the raster cannot be read or written
    """
    formula = db_formula(data_type)

    dataset = gdal.Open(input_path, gdal.GA_ReadOnly)
    if dataset is None:
        raise ExportError(f'Cannot open raster: {input_path}')

    out_dataset = None
    out_band = None
    try:
        if band < 1 or band > dataset.RasterCount:
            raise ExportError(f'Invalid band {band}. Raster has {dataset.RasterCount} bands.')

        src_band = dataset.GetRasterBand(band)
        nodata_input = src_band.GetNoDataValue()
        width = dataset.RasterXSize
        height = dataset.RasterYSize

        driver = gdal.GetDriverByName('GTiff')
        if driver is None:
            raise ExportError('GeoTIFF driver is not available')

        options = DEFAULT_CREATION_OPTIONS if creation_options is None else creation_options
        out_dataset = driver.Create(output_path, width, height, 1, gdal.GDT_Float32, options)
        if out_dataset is None:
            raise ExportError(f'Cannot create output raster: {output_path}')

        out_dataset.SetGeoTransform(dataset.GetGeoTransform())
        out_dataset.SetProjection(dataset.GetProjection())
        if dataset.GetGCPCount():
            out_dataset.SetGCPs(dataset.GetGCPs(), dataset.GetGCPProjection())

        out_band = out_dataset.GetRasterBand(1)
        out_band.SetNoDataValue(float(nodata_output))
        out_band.SetDescription(f'{data_type} converted to dB')

        stats = _StatsAccumulator()
        empty_blocks = 0

        for offset in range(0, height, block_rows):
            if is_canceled is not None and is_canceled():
                out_band = None
                out_dataset = None
                _remove_file(output_path)
                return {'canceled': True}

            rows = min(block_rows, height - offset)
            data = src_band.ReadAsArray(0, offset, width, rows)
            if data is None:
                raise ExportError(f'Cannot read raster rows {offset}-{offset + rows}')

            try:
                converted, info = convert_array_to_db(
                    data,
                    data_type,
                    nodata_value=nodata_input,
                    min_threshold=min_threshold,
                    nodata_output=nodata_output,
                )
            except ConversionError:
                # A stripe consisting solely of NoData is written unchanged
                empty_blocks += 1
                converted = np.full((rows, width), nodata_output, dtype=np.float32)
                info = None

            out_band.WriteArray(converted, 0, offset)
            if info is not None:
                stats.add(info)
            else:
                stats.total_pixels += int(converted.size)

            if progress_callback is not None:
                progress_callback(100.0 * (offset + rows) / height)

        if stats.valid_pixels == 0:
            raise ConversionError('No valid data to convert')

        out_band.FlushCache()
        out_band.ComputeStatistics(False)
        out_dataset.FlushCache()

        result = stats.as_dict()
        result.update({
            'canceled': False,
            'source_type': data_type,
            'formula': formula,
            'min_threshold': min_threshold,
            'nodata': float(nodata_output),
            'input_path': input_path,
            'output_path': output_path,
            'band': band,
            'width': width,
            'height': height,
            'empty_blocks': empty_blocks,
        })
        return result

    except Exception:
        out_band = None
        out_dataset = None
        _remove_file(output_path)
        raise
    finally:
        out_band = None
        out_dataset = None
        dataset = None


def _remove_file(path: str):
    """Delete a partially written output file, ignoring errors"""
    try:
        if os.path.exists(path):
            os.remove(path)
    except OSError:
        pass
