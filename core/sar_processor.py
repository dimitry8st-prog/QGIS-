# -*- coding: utf-8 -*-
"""
SAR data processing module - dB conversion and preprocessing
"""
import numpy as np
from typing import Any, Callable, Dict, Optional, Tuple
from enum import Enum
from qgis.core import QgsMessageLog, Qgis

from . import db_export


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
        min_threshold: float = 1e-10
    ) -> Tuple[np.ndarray, dict]:
        """Convert SAR data to dB scale
        
        Args:
            data: Input data array
            data_type: Type of input data (AMPLITUDE or INTENSITY)
            nodata_value: NoData value to preserve
            min_threshold: Minimum positive value threshold for log conversion
            
        Returns:
            Tuple of (converted_data, conversion_info)
            
        Raises:
            ConversionError: If conversion fails or data type is invalid
        """
        self.log(f'Converting {data_type.value} to dB (threshold: {min_threshold})')
        
        output, conversion_info = db_export.convert_array_to_db(
            data,
            data_type.value,
            nodata_value=nodata_value,
            min_threshold=min_threshold
        )
        
        self._log_conversion_info(conversion_info)
        
        return output, conversion_info
    
    def convert_raster_to_db(
        self,
        input_path: str,
        output_path: str,
        data_type: SarDataType,
        band: int = 1,
        min_threshold: float = 1e-10,
        progress_callback: Optional[Callable[[float], None]] = None,
        is_canceled: Optional[Callable[[], bool]] = None
    ) -> Dict[str, Any]:
        """Convert a raster band to dB and export it as a GeoTIFF
        
        Args:
            input_path: Path to the source raster
            output_path: Path of the GeoTIFF to create
            data_type: Type of input data (AMPLITUDE or INTENSITY)
            band: Band number to convert (1-based)
            min_threshold: Minimum positive value threshold for log conversion
            progress_callback: Called with progress in percent
            is_canceled: Called between blocks; conversion aborts when True
            
        Returns:
            Conversion statistics, with 'canceled' set when aborted
            
        Raises:
            ConversionError: If conversion fails or data type is invalid
            ExportError: If the raster cannot be read or written
        """
        self.log(
            f'Converting {data_type.value} band {band} of {input_path} to dB '
            f'(threshold: {min_threshold})'
        )
        
        info = db_export.convert_raster_to_db(
            input_path,
            output_path,
            data_type.value,
            band=band,
            min_threshold=min_threshold,
            progress_callback=progress_callback,
            is_canceled=is_canceled
        )
        
        if info.get('canceled'):
            self.log('Conversion canceled by user', Qgis.Warning)
            return info
        
        self._log_conversion_info(info)
        self.log(f'Exported dB raster to {output_path}', Qgis.Success)
        
        return info
    
    def _log_conversion_info(self, conversion_info: dict):
        """Log conversion statistics and data quality warnings
        
        Args:
            conversion_info: Statistics returned by the conversion
        """
        self.log(
            f'Conversion complete: {conversion_info["formula"]}, '
            f'Output range: [{conversion_info["output_min"]:.2f}, '
            f'{conversion_info["output_max"]:.2f}] dB'
        )
        
        if conversion_info['thresholded_values'] > 0:
            self.log(
                f'Warning: {conversion_info["thresholded_values"]} values were at or below '
                f'the threshold {conversion_info["min_threshold"]} and were clamped to it',
                Qgis.Warning
            )
        
        if conversion_info['negative_values'] > 0:
            self.log(
                f'Warning: {conversion_info["negative_values"]} negative values were found '
                f'and thresholded. Check if input data type is correct.',
                Qgis.Warning
            )
