# -*- coding: utf-8 -*-
"""
Test plugin loading
"""
import sys
import os

# Add plugin directory to path
plugin_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, plugin_dir)


def test_import_plugin():
    """Test that plugin module can be imported"""
    try:
        import plugin
        assert hasattr(plugin, 'SarGptAnalyzerPlugin')
    except ImportError as e:
        # Expected when running outside QGIS environment
        assert 'qgis' in str(e).lower()


def test_import_core_modules():
    """Test that core modules can be imported"""
    try:
        from core import exceptions
        from core import raster_validator
        from core import sar_processor
        
        # Check key classes exist
        assert hasattr(exceptions, 'RasterValidationError')
        assert hasattr(raster_validator, 'RasterValidator')
        assert hasattr(sar_processor, 'SarProcessor')
        assert hasattr(sar_processor, 'SarDataType')
        print('✓ Core modules imported successfully')
    except ImportError as e:
        if 'qgis' in str(e).lower():
            print('⚠ Skipping test - requires QGIS environment')
        else:
            raise


def test_sar_data_type_enum():
    """Test SarDataType enum"""
    try:
        from core.sar_processor import SarDataType
        
        assert SarDataType.AMPLITUDE.value == 'amplitude'
        assert SarDataType.INTENSITY.value == 'intensity'
        assert SarDataType.DB.value == 'db'
        assert SarDataType.UNKNOWN.value == 'unknown'
        print('✓ SarDataType enum correct')
    except ImportError as e:
        if 'qgis' in str(e).lower():
            print('⚠ Skipping test - requires QGIS environment')
        else:
            raise


def test_exceptions_module():
    """Test exceptions module (no QGIS dependency)"""
    from core import exceptions
    
    # Check all exception classes exist
    assert hasattr(exceptions, 'SarProcessingError')
    assert hasattr(exceptions, 'RasterValidationError')
    assert hasattr(exceptions, 'ConversionError')
    assert hasattr(exceptions, 'APIError')
    assert hasattr(exceptions, 'APIKeyMissingError')
    print('✓ Exception classes defined')


if __name__ == '__main__':
    print('Running SAR GPT Analyzer basic tests...\n')
    test_exceptions_module()
    test_import_core_modules()
    test_sar_data_type_enum()
    print('\n✓ All basic tests passed')
