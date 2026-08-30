# -*- coding: utf-8 -*-
"""
Main dialog for SAR GPT Analyzer
"""
import os
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QTabWidget, QWidget,
    QLabel, QPushButton, QFileDialog, QComboBox,
    QSpinBox, QDoubleSpinBox, QTextEdit, QProgressBar,
    QGroupBox, QFormLayout, QHBoxLayout, QCheckBox,
    QMessageBox
)
from qgis.PyQt.QtCore import Qt
from qgis.gui import QgsMapLayerComboBox, QgsFileWidget
from qgis.core import (
    QgsProject, QgsRasterLayer, QgsMapLayerProxyModel,
    QgsMessageLog, Qgis, QgsTask, QgsApplication
)

from ..core.raster_validator import RasterValidator
from ..core.sar_processor import SarProcessor, SarDataType
from ..core.db_task import ConvertToDbTask
from ..core.styling import apply_db_style
from ..core.exceptions import RasterValidationError


class SarGptAnalyzerDialog(QDialog):
    """Main dialog for SAR GPT Analyzer plugin"""
    
    def __init__(self, iface, parent=None):
        """Initialize dialog
        
        Args:
            iface: QGIS interface
            parent: Parent widget
        """
        super().__init__(parent)
        self.iface = iface
        self.validator = RasterValidator()
        self.processor = SarProcessor()
        self.current_metadata = None
        self.current_task = None
        
        self.setWindowTitle('SAR GPT Analyzer')
        self.setMinimumSize(800, 600)
        
        self.setup_ui()
    
    def setup_ui(self):
        """Setup user interface"""
        layout = QVBoxLayout()
        
        # Create tab widget
        self.tabs = QTabWidget()
        
        # Tab 1: Input Data
        self.tab_input = self.create_input_tab()
        self.tabs.addTab(self.tab_input, 'Input Data')
        
        # Tab 2: Preprocessing
        self.tab_preprocessing = self.create_preprocessing_tab()
        self.tabs.addTab(self.tab_preprocessing, 'Preprocessing')
        
        # Tab 3: AI Analysis (placeholder)
        self.tab_ai = QWidget()
        tab_ai_layout = QVBoxLayout()
        tab_ai_layout.addWidget(QLabel('AI Analysis (Coming Soon)'))
        self.tab_ai.setLayout(tab_ai_layout)
        self.tabs.addTab(self.tab_ai, 'AI Analysis')
        
        # Tab 4: Log
        self.tab_log = self.create_log_tab()
        self.tabs.addTab(self.tab_log, 'Log')
        
        layout.addWidget(self.tabs)
        
        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)
        
        # Buttons
        button_layout = QHBoxLayout()
        
        self.btn_process = QPushButton('Process')
        self.btn_process.clicked.connect(self.process_raster)
        self.btn_process.setEnabled(False)
        button_layout.addWidget(self.btn_process)
        
        self.btn_close = QPushButton('Close')
        self.btn_close.clicked.connect(self.close)
        button_layout.addWidget(self.btn_close)
        
        layout.addLayout(button_layout)
        
        self.setLayout(layout)
    
    def create_input_tab(self) -> QWidget:
        """Create input data tab
        
        Returns:
            Widget for input tab
        """
        widget = QWidget()
        layout = QVBoxLayout()
        
        # Input source group
        input_group = QGroupBox('Input Raster')
        input_layout = QFormLayout()
        
        # Layer selector
        self.layer_combo = QgsMapLayerComboBox()
        self.layer_combo.setFilters(QgsMapLayerProxyModel.RasterLayer)
        self.layer_combo.layerChanged.connect(self.on_layer_changed)
        input_layout.addRow('QGIS Layer:', self.layer_combo)
        
        # File selector
        self.file_widget = QgsFileWidget()
        self.file_widget.setStorageMode(QgsFileWidget.GetFile)
        self.file_widget.setFilter('Raster files (*.tif *.tiff *.img *.vrt);;All files (*.*)')
        self.file_widget.fileChanged.connect(self.on_file_changed)
        input_layout.addRow('Or File:', self.file_widget)
        
        # Band selector
        self.band_spin = QSpinBox()
        self.band_spin.setMinimum(1)
        self.band_spin.setValue(1)
        input_layout.addRow('Band:', self.band_spin)
        
        # Validate button
        self.btn_validate = QPushButton('Validate Raster')
        self.btn_validate.clicked.connect(self.validate_raster)
        input_layout.addRow('', self.btn_validate)
        
        input_group.setLayout(input_layout)
        layout.addWidget(input_group)
        
        # Metadata display
        metadata_group = QGroupBox('Raster Information')
        metadata_layout = QVBoxLayout()
        
        self.metadata_text = QTextEdit()
        self.metadata_text.setReadOnly(True)
        self.metadata_text.setMaximumHeight(200)
        metadata_layout.addWidget(self.metadata_text)
        
        metadata_group.setLayout(metadata_layout)
        layout.addWidget(metadata_group)
        
        layout.addStretch()
        widget.setLayout(layout)
        return widget
    
    def create_preprocessing_tab(self) -> QWidget:
        """Create preprocessing tab
        
        Returns:
            Widget for preprocessing tab
        """
        widget = QWidget()
        layout = QVBoxLayout()
        
        # Data type selection
        datatype_group = QGroupBox('Data Type')
        datatype_layout = QFormLayout()
        
        self.datatype_combo = QComboBox()
        self.datatype_combo.addItems(['Amplitude', 'Intensity', 'Already in dB'])
        datatype_layout.addRow('Input data type:', self.datatype_combo)
        
        self.threshold_spin = QDoubleSpinBox()
        self.threshold_spin.setDecimals(10)
        self.threshold_spin.setMinimum(1e-15)
        self.threshold_spin.setMaximum(1.0)
        self.threshold_spin.setValue(1e-10)
        self.threshold_spin.setSingleStep(1e-10)
        datatype_layout.addRow('Min threshold:', self.threshold_spin)
        
        datatype_group.setLayout(datatype_layout)
        layout.addWidget(datatype_group)
        
        # Output settings
        output_group = QGroupBox('Output')
        output_layout = QFormLayout()
        
        self.output_widget = QgsFileWidget()
        self.output_widget.setStorageMode(QgsFileWidget.SaveFile)
        self.output_widget.setFilter('GeoTIFF (*.tif *.tiff)')
        output_layout.addRow('Output file:', self.output_widget)
        
        self.add_to_canvas_check = QCheckBox('Add result to map')
        self.add_to_canvas_check.setChecked(True)
        output_layout.addRow('', self.add_to_canvas_check)
        
        output_group.setLayout(output_layout)
        layout.addWidget(output_group)
        
        layout.addStretch()
        widget.setLayout(layout)
        return widget
    
    def create_log_tab(self) -> QWidget:
        """Create log tab
        
        Returns:
            Widget for log tab
        """
        widget = QWidget()
        layout = QVBoxLayout()
        
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        layout.addWidget(self.log_text)
        
        widget.setLayout(layout)
        return widget
    
    def log(self, message: str, level: Qgis.MessageLevel = Qgis.Info):
        """Log message to QGIS log and dialog
        
        Args:
            message: Log message
            level: Message level
        """
        QgsMessageLog.logMessage(message, 'SAR GPT Analyzer', level)
        
        # Add to dialog log
        color = {
            Qgis.Info: 'black',
            Qgis.Warning: 'orange',
            Qgis.Critical: 'red',
            Qgis.Success: 'green'
        }.get(level, 'black')
        
        self.log_text.append(f'<span style="color:{color};">{message}</span>')
    
    def on_layer_changed(self, layer):
        """Handle layer selection change
        
        Args:
            layer: Selected layer
        """
        if layer:
            self.file_widget.setFilePath('')
            self.log(f'Selected layer: {layer.name()}')
    
    def on_file_changed(self, file_path):
        """Handle file selection change
        
        Args:
            file_path: Selected file path
        """
        if file_path:
            self.layer_combo.setLayer(None)
            self.log(f'Selected file: {file_path}')
    
    def get_input_path(self) -> str:
        """Get input raster path
        
        Returns:
            Path to input raster or empty string
        """
        # Check file widget first
        file_path = self.file_widget.filePath()
        if file_path:
            return file_path
        
        # Check layer combo
        layer = self.layer_combo.currentLayer()
        if layer:
            return layer.source()
        
        return ''
    
    def validate_raster(self):
        """Validate selected raster"""
        input_path = self.get_input_path()
        if not input_path:
            QMessageBox.warning(self, 'Error', 'Please select a raster layer or file')
            return
        
        band = self.band_spin.value()
        
        try:
            self.log(f'Validating raster: {input_path}, band {band}')
            self.current_metadata = self.validator.validate_raster(input_path, band)
            
            # Display metadata
            metadata_text = 'Validation successful!\n\n'
            for key, value in self.current_metadata.items():
                if key not in ['geotransform', 'projection']:  # Skip verbose fields
                    metadata_text += f'{key}: {value}\n'
            
            self.metadata_text.setPlainText(metadata_text)
            self.log('Validation successful', Qgis.Success)
            
            # Restrict band selection to available bands
            self.band_spin.setMaximum(self.current_metadata['band_count'])
            
            # Enable process button
            self.btn_process.setEnabled(True)
            
            # Suggest data type
            detected_type = self.processor.detect_data_type(
                self.current_metadata['valid_min'],
                self.current_metadata['valid_max'],
                self.current_metadata['valid_mean'],
                self.current_metadata['has_negative']
            )
            
            if detected_type != SarDataType.UNKNOWN:
                type_index = {
                    SarDataType.AMPLITUDE: 0,
                    SarDataType.INTENSITY: 1,
                    SarDataType.DB: 2
                }.get(detected_type, 0)
                self.datatype_combo.setCurrentIndex(type_index)
                self.log(f'Suggested data type: {detected_type.value}')
            
        except RasterValidationError as e:
            self.metadata_text.setPlainText(f'Validation failed:\n{str(e)}')
            self.log(f'Validation failed: {str(e)}', Qgis.Critical)
            self.btn_process.setEnabled(False)
            QMessageBox.critical(self, 'Validation Error', str(e))
    
    def get_selected_data_type(self) -> SarDataType:
        """Get the data type selected in the preprocessing tab
        
        Returns:
            Selected SAR data type
        """
        return [
            SarDataType.AMPLITUDE,
            SarDataType.INTENSITY,
            SarDataType.DB
        ][self.datatype_combo.currentIndex()]
    
    def process_raster(self):
        """Process raster (convert to dB and export)"""
        if not self.current_metadata:
            QMessageBox.warning(self, 'Error', 'Please validate raster first')
            return
        
        if self.current_task is not None:
            QMessageBox.warning(self, 'Error', 'Processing is already running')
            return
        
        output_path = self.output_widget.filePath()
        if not output_path:
            QMessageBox.warning(self, 'Error', 'Please specify output file')
            return
        
        if not os.path.splitext(output_path)[1]:
            output_path += '.tif'
        
        output_dir = os.path.dirname(os.path.abspath(output_path))
        if not os.path.isdir(output_dir):
            QMessageBox.warning(self, 'Error', f'Output directory does not exist: {output_dir}')
            return
        
        data_type = self.get_selected_data_type()
        if data_type == SarDataType.DB:
            QMessageBox.warning(
                self,
                'Error',
                'Input data is already in dB, no conversion is needed. '
                'Select Amplitude or Intensity to convert.'
            )
            return
        
        input_path = self.get_input_path()
        band = self.band_spin.value()
        
        self.log(
            f'Processing started: {data_type.value} band {band} of {input_path} '
            f'-> {output_path}'
        )
        
        task = ConvertToDbTask(
            f'SAR dB conversion: {os.path.basename(output_path)}',
            input_path,
            output_path,
            data_type,
            band=band,
            min_threshold=self.threshold_spin.value()
        )
        task.progressChanged.connect(lambda progress: self.progress_bar.setValue(int(progress)))
        task.taskCompleted.connect(lambda: self.on_task_finished(task, True))
        task.taskTerminated.connect(lambda: self.on_task_finished(task, False))
        
        self.current_task = task
        self.set_processing_state(True)
        QgsApplication.taskManager().addTask(task)
    
    def set_processing_state(self, running: bool):
        """Enable or disable controls while processing
        
        Args:
            running: Whether a conversion is running
        """
        self.progress_bar.setVisible(running)
        self.progress_bar.setValue(0)
        self.btn_process.setEnabled(not running)
        self.btn_validate.setEnabled(not running)
    
    def on_task_finished(self, task: ConvertToDbTask, success: bool):
        """Handle conversion task completion
        
        Args:
            task: Finished task
            success: Whether the conversion produced an output
        """
        self.current_task = None
        self.set_processing_state(False)
        
        if not success:
            if task.exception is not None:
                self.log(f'Processing failed: {task.exception}', Qgis.Critical)
                QMessageBox.critical(self, 'Processing Error', str(task.exception))
            else:
                self.log('Processing canceled', Qgis.Warning)
            return
        
        info = task.result_info or {}
        self.log(
            f'Processing complete: {info.get("formula")}, '
            f'output range [{info.get("output_min"):.2f}, {info.get("output_max"):.2f}] dB, '
            f'valid pixels: {info.get("valid_pixels")}',
            Qgis.Success
        )
        
        if self.add_to_canvas_check.isChecked():
            self.add_result_layer(task.output_path)
    
    def add_result_layer(self, output_path: str):
        """Add the converted raster to the map canvas
        
        Args:
            output_path: Path of the created GeoTIFF
        """
        layer_name = os.path.splitext(os.path.basename(output_path))[0]
        layer = QgsRasterLayer(output_path, layer_name)
        
        if not layer.isValid():
            self.log(f'Cannot load result layer: {output_path}', Qgis.Critical)
            return
        
        apply_db_style(layer)
        QgsProject.instance().addMapLayer(layer)
        self.log(f'Added layer to map: {layer_name}', Qgis.Success)
