# -*- coding: utf-8 -*-
"""
SAR data processing module - dB conversion and preprocessing
"""
import os
from enum import Enum
from typing import Callable, Optional, Tuple

import numpy as np
from osgeo import gdal
from qgis.core import QgsMessageLog, Qgis

from .exceptions import ConversionError, ExportError


class SarDataType(Enum):
    """SAR data types for conversion"""
    AMPLITUDE = 'amplitude'
    INTENSITY = 'intensity'
    DB = 'db'
    UNKNOWN = 'unknown'


class SarProcessor:
    """Process SAR raster data"""
    
    def __init__(self):
        """Initialize processor"""
        self.log_name = 'SAR GPT Analyzer'
    
    def log(self, message: str, level: Qgis.MessageLevel = Qgis.Info):
        """Write message to QGIS log
        
        Args:
            message: Log message
            level: Message level
        """
        QgsMessageLog.logMessage(message, self.log_name, level)
    
    def detect_data_type(
        self,
        min_val: float,
        max_val: float,
        mean_val: float,
        has_negative: bool
    ) -> SarDataType:
        """Attempt to detect SAR data type from statistics
        
        Args:
            min_val: Minimum value
            max_val: Maximum value
            mean_val: Mean value
            has_negative: Whether data contains negative values
            
        Returns:
            Detected data type (or UNKNOWN)
            
        Note:
            This is a heuristic detection and should be confirmed by user
        """
        # dB values are typically negative or in range [-50, 50]
        if has_negative:
            if min_val < -100 or max_val > 100:
                self.log('Data contains large negative/positive values - may be already in dB', Qgis.Warning)
                return SarDataType.DB
            elif min_val >= -60 and max_val <= 20:
                self.log('Data range suggests dB values')
                return SarDataType.DB
        
        # Amplitude values typically in range [0, 10000] or similar
        # Intensity values typically in range [0, 100000000] or similar
        if min_val >= 0:
            if max_val <= 10000 and mean_val < 1000:
                self.log('Data range suggests amplitude values')
                return SarDataType.AMPLITUDE
            elif max_val > 10000:
                self.log('Data range suggests intensity values')
                return SarDataType.INTENSITY
        
        self.log('Cannot reliably detect data type', Qgis.Warning)
        return SarDataType.UNKNOWN
    
    def convert_to_db(
        self,
        data: np.ndarray,
        data_type: SarDataType,
        nodata_value: Optional[float] = None,
        min_threshold: float = 1e-10,
        emit_log: bool = True
    ) -> Tuple[np.ndarray, dict]:
        """Convert SAR data to dB scale
        
        Args:
            data: Input data array
            data_type: Type of input data (AMPLITUDE or INTENSITY)
            nodata_value: NoData value to preserve
            min_threshold: Minimum positive value threshold for log conversion
            emit_log: Whether to write QGIS log messages
            
        Returns:
            Tuple of (converted_data, conversion_info)
            
        Raises:
            ConversionError: If conversion fails or data type is invalid
        """
        if emit_log:
            self.log(f'Converting {data_type.value} to dB (threshold: {min_threshold})')
        
        if data_type == SarDataType.DB:
            raise ConversionError('Data is already in dB. Cannot convert again.')
        
        if data_type not in [SarDataType.AMPLITUDE, SarDataType.INTENSITY]:
            raise ConversionError(
                f'Cannot convert {data_type.value} to dB. '
                f'Only AMPLITUDE and INTENSITY are supported.'
            )
        
        # Create output array
        output = np.zeros_like(data, dtype=np.float32)
        
        # Create mask for valid data
        if nodata_value is not None:
            valid_mask = data != nodata_value
        else:
            valid_mask = np.isfinite(data)
        
        # Get valid data
        valid_data = data[valid_mask]
        
        if len(valid_data) == 0:
            raise ConversionError('No valid data to convert')
        
        # Count special values
        zero_count = np.sum(valid_data == 0)
        negative_count = np.sum(valid_data < 0)
        positive_count = np.sum(valid_data > 0)
        
        # Apply threshold to handle zeros and very small values
        valid_data_thresholded = np.where(
            valid_data > min_threshold,
            valid_data,
            min_threshold
        )
        
        # Apply conversion formula
        if data_type == SarDataType.AMPLITUDE:
            # dB = 20 * log10(A)
            converted = 20.0 * np.log10(valid_data_thresholded)
            formula = '20 * log10(amplitude)'
        else:  # INTENSITY
            # dB = 10 * log10(I)
            converted = 10.0 * np.log10(valid_data_thresholded)
            formula = '10 * log10(intensity)'
        
        # Place converted values back
        output[valid_mask] = converted
        
        # Preserve NoData
        if nodata_value is not None:
            output[~valid_mask] = nodata_value
        else:
            output[~valid_mask] = np.nan
        
        # Prepare conversion info
        conversion_info = {
            'source_type': data_type.value,
            'formula': formula,
            'min_threshold': min_threshold,
            'total_pixels': data.size,
            'valid_pixels': int(np.sum(valid_mask)),
            'nodata_pixels': int(np.sum(~valid_mask)),
            'zero_values': int(zero_count),
            'negative_values': int(negative_count),
            'positive_values': int(positive_count),
            'thresholded_values': int(np.sum((valid_data > 0) & (valid_data <= min_threshold))),
            'output_min': float(np.min(converted)),
            'output_max': float(np.max(converted)),
            'output_mean': float(np.mean(converted))
        }
        
        if emit_log:
            self.log(
                f'Conversion complete: {formula}, '
                f'Output range: [{conversion_info["output_min"]:.2f}, {conversion_info["output_max"]:.2f}] dB'
            )
            
            if conversion_info['thresholded_values'] > 0:
                self.log(
                    f'Warning: {conversion_info["thresholded_values"]} values were below threshold '
                    f'and set to {min_threshold}',
                    Qgis.Warning
                )
            
            if negative_count > 0:
                self.log(
                    f'Warning: {negative_count} negative values were found and thresholded. '
                    f'Check if input data type is correct.',
                    Qgis.Warning
                )
        
        return output, conversion_info

    def process_to_geotiff(
        self,
        input_path: str,
        output_path: str,
        data_type: SarDataType,
        band: int = 1,
        nodata_value: Optional[float] = None,
        min_threshold: float = 1e-10,
        tile_size: int = 512,
        progress: Optional[Callable[[float, str], Optional[bool]]] = None
    ) -> dict:
        """Convert a SAR raster to dB and write a compressed GeoTIFF.
        
        If data_type is DB, the band is copied without conversion.
        Geotransform, CRS and NoData are preserved. Processing is tiled.
        
        Args:
            input_path: Source raster path
            output_path: Destination GeoTIFF path
            data_type: Input data type
            band: 1-based band index
            nodata_value: NoData to preserve (None = use source band NoData)
            min_threshold: Minimum positive value for log conversion
            tile_size: Read/write window size in pixels
            progress: Optional callback(percent, message). Return False to cancel.
            
        Returns:
            Dictionary with conversion/export statistics
            
        Raises:
            ConversionError: If conversion fails
            ExportError: If the file cannot be written or the task is cancelled
        """
        def report(percent: float, message: str):
            if progress is None:
                return
            keep = progress(percent, message)
            if keep is False:
                raise ExportError('Processing cancelled')
        
        if not output_path:
            raise ExportError('Output path is empty')
        
        root, ext = os.path.splitext(output_path)
        if ext.lower() not in ('.tif', '.tiff'):
            output_path = output_path + '.tif'
        
        input_norm = os.path.normcase(os.path.abspath(input_path))
        output_norm = os.path.normcase(os.path.abspath(output_path))
        if input_norm == output_norm:
            raise ExportError('Output file must be different from the input file')
        
        out_dir = os.path.dirname(output_path)
        if out_dir and not os.path.isdir(out_dir):
            raise ExportError(f'Output directory does not exist: {out_dir}')
        
        gdal.UseExceptions()
        src = None
        dst = None
        
        try:
            report(1, 'Opening input raster')
            src = gdal.Open(input_path, gdal.GA_ReadOnly)
            if src is None:
                raise ExportError(f'Cannot open raster: {input_path}')
            
            if band < 1 or band > src.RasterCount:
                raise ExportError(
                    f'Invalid band {band}. Raster has {src.RasterCount} bands.'
                )
            
            src_band = src.GetRasterBand(band)
            width = src.RasterXSize
            height = src.RasterYSize
            geotransform = src.GetGeoTransform()
            projection = src.GetProjection()
            
            if nodata_value is None:
                nodata_value = src_band.GetNoDataValue()
            
            driver = gdal.GetDriverByName('GTiff')
            if driver is None:
                raise ExportError('GDAL GeoTIFF driver is not available')
            
            report(5, 'Creating output GeoTIFF')
            dst = driver.Create(
                output_path,
                width,
                height,
                1,
                gdal.GDT_Float32,
                options=['COMPRESS=LZW', 'TILED=YES', 'BIGTIFF=IF_SAFER']
            )
            if dst is None:
                raise ExportError(f'Cannot create GeoTIFF: {output_path}')
            
            if geotransform:
                dst.SetGeoTransform(geotransform)
            if projection:
                dst.SetProjection(projection)
            
            dst_band = dst.GetRasterBand(1)
            if nodata_value is not None:
                dst_band.SetNoDataValue(float(nodata_value))
            
            skip_conversion = data_type == SarDataType.DB
            formula = 'none (already dB)' if skip_conversion else (
                '20 * log10(amplitude)' if data_type == SarDataType.AMPLITUDE
                else '10 * log10(intensity)'
            )
            dst_band.SetDescription('sigma0_dB' if not skip_conversion else 'sigma0_db_copy')
            dst.SetMetadataItem('SAR_GPT_SOURCE_TYPE', data_type.value)
            dst.SetMetadataItem('SAR_GPT_FORMULA', formula)
            
            merged = {
                'source_type': data_type.value,
                'formula': formula,
                'min_threshold': min_threshold,
                'converted': not skip_conversion,
                'output_path': output_path,
                'width': width,
                'height': height,
                'total_pixels': width * height,
                'valid_pixels': 0,
                'nodata_pixels': 0,
                'zero_values': 0,
                'negative_values': 0,
                'positive_values': 0,
                'thresholded_values': 0,
                'output_min': None,
                'output_max': None,
                'output_mean': None,
            }
            value_sum = 0.0
            tiles_with_data = 0
            
            n_tiles_y = int(np.ceil(height / tile_size))
            n_tiles_x = int(np.ceil(width / tile_size))
            n_tiles = max(1, n_tiles_y * n_tiles_x)
            tile_index = 0
            
            self.log(
                f'Exporting {width}x{height} to {output_path} '
                f'({data_type.value}, tile {tile_size}px)'
            )
            
            for y in range(0, height, tile_size):
                rows = min(tile_size, height - y)
                for x in range(0, width, tile_size):
                    cols = min(tile_size, width - x)
                    data = src_band.ReadAsArray(x, y, cols, rows)
                    if data is None:
                        raise ExportError(f'Cannot read window x={x} y={y}')
                    
                    if skip_conversion:
                        out = np.array(data, dtype=np.float32, copy=True)
                        if nodata_value is not None:
                            valid_mask = data != nodata_value
                        else:
                            valid_mask = np.isfinite(data)
                        valid = data[valid_mask]
                        info = {
                            'valid_pixels': int(np.sum(valid_mask)),
                            'nodata_pixels': int(np.sum(~valid_mask)),
                            'zero_values': int(np.sum(valid == 0)) if valid.size else 0,
                            'negative_values': int(np.sum(valid < 0)) if valid.size else 0,
                            'positive_values': int(np.sum(valid > 0)) if valid.size else 0,
                            'thresholded_values': 0,
                            'output_min': float(np.min(valid)) if valid.size else None,
                            'output_max': float(np.max(valid)) if valid.size else None,
                            'output_mean': float(np.mean(valid)) if valid.size else None,
                        }
                    else:
                        if nodata_value is not None:
                            all_nodata = bool(np.all(data == nodata_value))
                        else:
                            all_nodata = not bool(np.any(np.isfinite(data)))
                        
                        if all_nodata:
                            fill = nodata_value if nodata_value is not None else np.nan
                            out = np.full(data.shape, fill, dtype=np.float32)
                            info = {
                                'valid_pixels': 0,
                                'nodata_pixels': int(data.size),
                                'zero_values': 0,
                                'negative_values': 0,
                                'positive_values': 0,
                                'thresholded_values': 0,
                                'output_min': None,
                                'output_max': None,
                                'output_mean': None,
                            }
                        else:
                            out, info = self.convert_to_db(
                                data,
                                data_type,
                                nodata_value=nodata_value,
                                min_threshold=min_threshold,
                                emit_log=False
                            )
                    
                    dst_band.WriteArray(out, x, y)
                    
                    merged['valid_pixels'] += info['valid_pixels']
                    merged['nodata_pixels'] += info['nodata_pixels']
                    merged['zero_values'] += info['zero_values']
                    merged['negative_values'] += info['negative_values']
                    merged['positive_values'] += info['positive_values']
                    merged['thresholded_values'] += info['thresholded_values']
                    if info['output_min'] is not None:
                        tiles_with_data += 1
                        value_sum += info['output_mean'] * info['valid_pixels']
                        if merged['output_min'] is None:
                            merged['output_min'] = info['output_min']
                            merged['output_max'] = info['output_max']
                        else:
                            merged['output_min'] = min(merged['output_min'], info['output_min'])
                            merged['output_max'] = max(merged['output_max'], info['output_max'])
                    
                    tile_index += 1
                    percent = 5.0 + 90.0 * tile_index / n_tiles
                    report(percent, f'Tile {tile_index}/{n_tiles}')
            
            if merged['valid_pixels'] == 0:
                raise ConversionError('No valid data to convert')
            
            if merged['valid_pixels'] > 0 and tiles_with_data > 0:
                merged['output_mean'] = float(value_sum / merged['valid_pixels'])
            
            dst_band.FlushCache()
            dst.FlushCache()
            report(100, 'Done')
            
            self.log(
                f'Export complete: {output_path}, '
                f'range [{merged["output_min"]:.2f}, {merged["output_max"]:.2f}] dB'
            )
            if merged['thresholded_values'] > 0:
                self.log(
                    f'Warning: {merged["thresholded_values"]} values were below threshold '
                    f'and set to {min_threshold}',
                    Qgis.Warning
                )
            if merged['negative_values'] > 0 and not skip_conversion:
                self.log(
                    f'Warning: {merged["negative_values"]} negative values were found '
                    f'and thresholded. Check if input data type is correct.',
                    Qgis.Warning
                )
            
            return merged
        
        except (ConversionError, ExportError):
            if dst is not None:
                dst = None
            if output_path and os.path.exists(output_path):
                try:
                    os.remove(output_path)
                except OSError:
                    pass
            raise
        except Exception as e:
            if dst is not None:
                dst = None
            if output_path and os.path.exists(output_path):
                try:
                    os.remove(output_path)
                except OSError:
                    pass
            raise ExportError(f'Failed to export GeoTIFF: {e}') from e
        finally:
            dst = None
            src = None
