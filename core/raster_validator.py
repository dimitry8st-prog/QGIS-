# -*- coding: utf-8 -*-
"""
Raster validation module for SAR data
"""
import os
from typing import Dict, Any, Optional
from qgis.core import (
    QgsRasterLayer,
    QgsMessageLog,
    Qgis
)
from osgeo import gdal
import numpy as np

from .exceptions import (
    RasterValidationError,
    NoGeoreferenceError,
    NoCRSError,
    InvalidBandError,
    NoDataError,
    InvalidValueRangeError
)


class RasterValidator:
    """Validates SAR raster data"""
    
    def __init__(self):
        """Initialize validator"""
        self.log_name = 'SAR GPT Analyzer'
    
    def log(self, message: str, level: Qgis.MessageLevel = Qgis.Info):
        """Write message to QGIS log
        
        Args:
            message: Log message
            level: Message level
        """
        QgsMessageLog.logMessage(message, self.log_name, level)
    
    def validate_raster(self, raster_path: str, band: int = 1) -> Dict[str, Any]:
        """Validate SAR raster and extract metadata
        
        Args:
            raster_path: Path to raster file
            band: Band number to validate (1-based)
            
        Returns:
            Dictionary with validation results and metadata
            
        Raises:
            RasterValidationError: If validation fails
        """
        self.log(f'Validating raster: {raster_path}')
        
        # Check file exists
        if not os.path.exists(raster_path):
            raise RasterValidationError(f'File does not exist: {raster_path}')
        
        # Check file is readable
        if not os.access(raster_path, os.R_OK):
            raise RasterValidationError(f'File is not readable: {raster_path}')
        
        # Open with GDAL
        try:
            dataset = gdal.Open(raster_path, gdal.GA_ReadOnly)
            if dataset is None:
                raise RasterValidationError(f'Cannot open raster with GDAL: {raster_path}')
        except Exception as e:
            raise RasterValidationError(f'Error opening raster: {str(e)}')
        
        try:
            metadata = self._extract_metadata(dataset, band)
            self._validate_georeference(dataset, metadata)
            self._validate_band(dataset, band, metadata)
            self._validate_values(dataset, band, metadata)
            
            self.log(f'Validation successful: {metadata}')
            return metadata
            
        finally:
            dataset = None  # Close dataset
    
    def _extract_metadata(self, dataset: gdal.Dataset, band: int) -> Dict[str, Any]:
        """Extract basic metadata from dataset
        
        Args:
            dataset: GDAL dataset
            band: Band number
            
        Returns:
            Dictionary with metadata
        """
        metadata = {
            'width': dataset.RasterXSize,
            'height': dataset.RasterYSize,
            'band_count': dataset.RasterCount,
            'driver': dataset.GetDriver().ShortName,
            'band': band
        }
        
        # Get geotransform
        geotransform = dataset.GetGeoTransform()
        if geotransform:
            metadata['geotransform'] = geotransform
            metadata['pixel_width'] = abs(geotransform[1])
            metadata['pixel_height'] = abs(geotransform[5])
        
        # Get projection
        projection = dataset.GetProjection()
        if projection:
            metadata['projection'] = projection
        
        # Get CRS
        spatial_ref = dataset.GetSpatialRef()
        if spatial_ref:
            metadata['crs'] = spatial_ref.GetName()
            metadata['epsg'] = spatial_ref.GetAuthorityCode(None)
        
        return metadata
    
    def _validate_georeference(self, dataset: gdal.Dataset, metadata: Dict[str, Any]):
        """Validate georeference information
        
        Args:
            dataset: GDAL dataset
            metadata: Metadata dictionary
            
        Raises:
            NoGeoreferenceError: If no georeference found
            NoCRSError: If no CRS found
        """
        if 'geotransform' not in metadata:
            raise NoGeoreferenceError('Raster has no georeference information')
        
        if 'projection' not in metadata or not metadata['projection']:
            raise NoCRSError('Raster has no CRS defined')
        
        self.log(f"CRS: {metadata.get('crs', 'Unknown')}, EPSG: {metadata.get('epsg', 'Unknown')}")
    
    def _validate_band(self, dataset: gdal.Dataset, band: int, metadata: Dict[str, Any]):
        """Validate band exists and get band metadata
        
        Args:
            dataset: GDAL dataset
            band: Band number (1-based)
            metadata: Metadata dictionary to update
            
        Raises:
            InvalidBandError: If band is invalid
        """
        if band < 1 or band > dataset.RasterCount:
            raise InvalidBandError(
                f'Invalid band {band}. Raster has {dataset.RasterCount} bands.'
            )
        
        raster_band = dataset.GetRasterBand(band)
        
        # Get data type
        gdal_type = raster_band.DataType
        metadata['data_type'] = gdal.GetDataTypeName(gdal_type)
        
        # Get NoData value
        nodata = raster_band.GetNoDataValue()
        metadata['nodata'] = nodata
        
        # Get statistics (may trigger computation)
        try:
            stats = raster_band.GetStatistics(False, False)  # Don't compute if not available
            if stats and stats[0] != stats[1]:  # Valid stats
                metadata['min'] = stats[0]
                metadata['max'] = stats[1]
                metadata['mean'] = stats[2]
                metadata['stddev'] = stats[3]
        except:
            pass  # Stats not available, will compute later
        
        self.log(f"Band {band}: {metadata['data_type']}, NoData: {nodata}")
    
    def _validate_values(self, dataset: gdal.Dataset, band: int, metadata: Dict[str, Any]):
        """Validate raster values by sampling
        
        Args:
            dataset: GDAL dataset
            band: Band number
            metadata: Metadata dictionary to update
            
        Raises:
            NoDataError: If all values are NoData
            InvalidValueRangeError: If values are unexpected
        """
        raster_band = dataset.GetRasterBand(band)
        
        # Read a sample of data (first 512x512 or full if smaller)
        sample_size = min(512, dataset.RasterXSize, dataset.RasterYSize)
        data = raster_band.ReadAsArray(0, 0, sample_size, sample_size)
        
        if data is None:
            raise RasterValidationError('Cannot read raster data')
        
        nodata = metadata.get('nodata')
        
        # Create mask for valid data
        if nodata is not None:
            valid_mask = data != nodata
        else:
            valid_mask = np.isfinite(data)
        
        valid_data = data[valid_mask]
        
        if len(valid_data) == 0:
            raise NoDataError('Raster contains only NoData values')
        
        # Calculate statistics on valid data
        metadata['valid_min'] = float(np.min(valid_data))
        metadata['valid_max'] = float(np.max(valid_data))
        metadata['valid_mean'] = float(np.mean(valid_data))
        metadata['valid_stddev'] = float(np.std(valid_data))
        metadata['valid_count'] = int(np.sum(valid_mask))
        metadata['nodata_count'] = int(np.sum(~valid_mask))
        metadata['valid_percentage'] = 100.0 * metadata['valid_count'] / data.size
        
        # Check for negative values
        negative_count = int(np.sum(valid_data < 0))
        metadata['negative_count'] = negative_count
        metadata['has_negative'] = negative_count > 0
        
        # Check for zero values
        zero_count = int(np.sum(valid_data == 0))
        metadata['zero_count'] = zero_count
        metadata['has_zero'] = zero_count > 0
        
        # Check for positive values
        positive_count = int(np.sum(valid_data > 0))
        metadata['positive_count'] = positive_count
        metadata['has_positive'] = positive_count > 0
        
        self.log(
            f'Value range: [{metadata["valid_min"]:.4f}, {metadata["valid_max"]:.4f}], '
            f'Mean: {metadata["valid_mean"]:.4f}, Valid: {metadata["valid_percentage"]:.1f}%'
        )
        
        # Warn about negative values (unusual for SAR intensity/amplitude)
        if metadata['has_negative']:
            self.log(
                f'Warning: Raster contains {negative_count} negative values. '
                f'This may indicate dB values or processing artifacts.',
                Qgis.Warning
            )
        
        # Warn if mostly zeros
        if metadata['has_zero'] and zero_count > 0.5 * len(valid_data):
            self.log(
                f'Warning: {zero_count} zero values ({100*zero_count/len(valid_data):.1f}%). '
                f'This may cause issues with dB conversion.',
                Qgis.Warning
            )
