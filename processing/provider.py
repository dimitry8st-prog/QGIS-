# -*- coding: utf-8 -*-
"""
Processing provider for SAR GPT Analyzer
"""
from qgis.core import QgsProcessingProvider
from qgis.PyQt.QtGui import QIcon
import os


class SarGptProcessingProvider(QgsProcessingProvider):
    """Processing provider for SAR GPT Analyzer"""
    
    def __init__(self):
        """Initialize provider"""
        super().__init__()
        self.algs = []
    
    def load(self):
        """Load provider"""
        self.refreshAlgorithms()
        return True
    
    def unload(self):
        """Unload provider"""
        pass
    
    def loadAlgorithms(self):
        """Load algorithms
        
        Note: Algorithms will be implemented in subsequent steps
        """
        # TODO: Add algorithms:
        # - ValidateSarRasterAlgorithm
        # - ConvertToDbAlgorithm
        # - ClipReprojectAlgorithm
        # - ExportSarAlgorithm
        # - GptAnalysisAlgorithm
        pass
    
    def id(self):
        """Provider ID
        
        Returns:
            Provider ID string
        """
        return 'sargpt'
    
    def name(self):
        """Provider name
        
        Returns:
            Provider name string
        """
        return 'SAR GPT Analyzer'
    
    def longName(self):
        """Provider long name
        
        Returns:
            Long name string
        """
        return 'SAR preprocessing and GPT analysis'
    
    def icon(self):
        """Provider icon
        
        Returns:
            QIcon for provider
        """
        icon_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'icon.png')
        if os.path.exists(icon_path):
            return QIcon(icon_path)
        return QgsProcessingProvider.icon(self)
