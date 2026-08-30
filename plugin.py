# -*- coding: utf-8 -*-
"""
Main plugin class for SAR GPT Analyzer
"""
import os
from qgis.PyQt.QtCore import QTranslator, QCoreApplication
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction
from qgis.core import QgsApplication

# Dialog is imported in run() so a GUI import error cannot break classFactory().


class SarGptAnalyzerPlugin:
    """QGIS Plugin Implementation for SAR GPT Analyzer"""

    def __init__(self, iface):
        """Constructor
        
        Args:
            iface: A QGIS interface instance
        """
        self.iface = iface
        self.plugin_dir = os.path.dirname(__file__)
        
        # Initialize locale
        locale_path = os.path.join(
            self.plugin_dir,
            'i18n',
            f'SarGptAnalyzer_{QCoreApplication.locale().name()}.qm'
        )
        
        if os.path.exists(locale_path):
            self.translator = QTranslator()
            self.translator.load(locale_path)
            QCoreApplication.installTranslator(self.translator)
        
        # Plugin components
        self.actions = []
        self.menu = self.tr('&SAR GPT Analyzer')
        self.toolbar = None
        self.dialog = None
        self.processing_provider = None

    def tr(self, message):
        """Get the translation for a string using Qt translation API
        
        Args:
            message: String for translation
            
        Returns:
            Translated string
        """
        return QCoreApplication.translate('SarGptAnalyzer', message)

    def add_action(
        self,
        icon_path,
        text,
        callback,
        enabled_flag=True,
        add_to_menu=True,
        add_to_toolbar=True,
        status_tip=None,
        whats_this=None,
        parent=None
    ):
        """Add a toolbar icon to the toolbar
        
        Args:
            icon_path: Path to the icon for this action
            text: Text that should be shown in menu items for this action
            callback: Function to be called when the action is triggered
            enabled_flag: A flag indicating if the action should be enabled by default
            add_to_menu: Flag indicating whether the action should also be added to the menu
            add_to_toolbar: Flag indicating whether the action should also be added to the toolbar
            status_tip: Optional text to show in a popup when mouse pointer hovers over the action
            whats_this: Optional text to show in the status bar when the mouse pointer hovers over the action
            parent: Parent widget for the new action
            
        Returns:
            The action that was created
        """
        icon = QIcon(icon_path)
        action = QAction(icon, text, parent)
        action.triggered.connect(callback)
        action.setEnabled(enabled_flag)

        if status_tip is not None:
            action.setStatusTip(status_tip)

        if whats_this is not None:
            action.setWhatsThis(whats_this)

        if add_to_toolbar:
            if self.toolbar is None:
                self.toolbar = self.iface.addToolBar('SAR GPT Analyzer')
                self.toolbar.setObjectName('SarGptAnalyzerToolbar')
            self.toolbar.addAction(action)

        if add_to_menu:
            self.iface.addPluginToRasterMenu(
                self.menu,
                action
            )

        self.actions.append(action)
        return action

    def initGui(self):
        """Create the menu entries and toolbar icons inside the QGIS GUI"""
        icon_path = os.path.join(self.plugin_dir, 'icon.png')
        
        self.add_action(
            icon_path,
            text=self.tr('SAR GPT Analyzer'),
            callback=self.run,
            parent=self.iface.mainWindow(),
            status_tip=self.tr('Open SAR GPT Analyzer'),
            whats_this=self.tr('Preprocess SAR imagery and generate AI interpretations')
        )
        
        # Register Processing provider
        from .processing.provider import SarGptProcessingProvider
        self.processing_provider = SarGptProcessingProvider()
        QgsApplication.processingRegistry().addProvider(self.processing_provider)

    def unload(self):
        """Removes the plugin menu item and icon from QGIS GUI"""
        # Remove actions
        for action in self.actions:
            self.iface.removePluginRasterMenu(
                self.tr('&SAR GPT Analyzer'),
                action
            )
            if self.toolbar is not None:
                self.toolbar.removeAction(action)
        
        # Remove toolbar
        if self.toolbar is not None:
            del self.toolbar
            self.toolbar = None
        
        # Remove Processing provider
        if self.processing_provider is not None:
            QgsApplication.processingRegistry().removeProvider(self.processing_provider)
            self.processing_provider = None
        
        # Clean up dialog
        if self.dialog is not None:
            self.dialog.close()
            self.dialog = None
        
        # Clear actions list
        self.actions = []

    def run(self):
        """Run method that performs all the real work"""
        from .gui.main_dialog import SarGptAnalyzerDialog
        
        # Create the dialog with elements (after translation) and keep reference
        # Only create dialog if it doesn't exist or was closed
        if self.dialog is None or not self.dialog.isVisible():
            self.dialog = SarGptAnalyzerDialog(self.iface)
        
        # Show the dialog
        self.dialog.show()
        # Bring it to the front
        self.dialog.raise_()
        self.dialog.activateWindow()
