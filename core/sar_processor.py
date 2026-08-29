# -*- coding: utf-8 -*-
"""
SAR data processing module - dB conversion and preprocessing
"""
import numpy as np
from typing import Optional, Tuple
from enum import Enum
from qgis.core import QgsMessageLog, Qgis

from .exceptions import ConversionError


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
