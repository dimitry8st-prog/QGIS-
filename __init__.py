# -*- coding: utf-8 -*-
"""
SAR GPT Analyzer - QGIS Plugin
Preprocessing SAR raster imagery and AI-assisted interpretation
"""

def classFactory(iface):
    """Load SarGptAnalyzerPlugin class from plugin.py
    
    Args:
        iface: A QGIS interface instance
        
    Returns:
        SarGptAnalyzerPlugin instance
    """
    from .plugin import SarGptAnalyzerPlugin
    return SarGptAnalyzerPlugin(iface)
