# -*- coding: utf-8 -*-
"""
Custom exceptions for SAR GPT Analyzer
"""


class SarProcessingError(Exception):
    """Base exception for SAR processing errors"""
    pass


class RasterValidationError(SarProcessingError):
    """Raised when raster validation fails"""
    pass


class NoGeoreferenceError(RasterValidationError):
    """Raised when raster has no georeference information"""
    pass


class NoCRSError(RasterValidationError):
    """Raised when raster has no CRS defined"""
    pass


class InvalidBandError(RasterValidationError):
    """Raised when requested band is invalid"""
    pass


class NoDataError(RasterValidationError):
    """Raised when raster is entirely NoData"""
    pass


class InvalidValueRangeError(RasterValidationError):
    """Raised when raster values are outside expected range"""
    pass


class ConversionError(SarProcessingError):
    """Raised when dB conversion fails"""
    pass


class ExportError(SarProcessingError):
    """Raised when export operation fails"""
    pass


class APIError(Exception):
    """Base exception for API errors"""
    pass


class APIKeyMissingError(APIError):
    """Raised when OpenAI API key is not configured"""
    pass


class APIAuthenticationError(APIError):
    """Raised when API authentication fails"""
    pass


class APIRateLimitError(APIError):
    """Raised when API rate limit is exceeded"""
    pass


class APITimeoutError(APIError):
    """Raised when API request times out"""
    pass


class APIResponseError(APIError):
    """Raised when API returns invalid response"""
    pass
