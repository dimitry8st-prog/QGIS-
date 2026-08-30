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
    QgsMessageLog, Qgis, QgsTask, QgsApplication,
    QgsSingleBandGrayRenderer, QgsContrastEnhancement
)

from ..core.raster_validator import RasterValidator
from ..core.sar_processor import SarProcessor, SarDataType
from ..core.exceptions import ConversionError, ExportError, RasterValidationError


class SarConvertTask(QgsTask):
    """Background task: convert SAR raster to dB GeoTIFF."""

    def __init__(
        self,
        processor: SarProcessor,
        input_path: str,
        output_path: str,
        data_type: SarDataType,
        band: int,
        nodata_value,
        min_threshold: float
    ):
        super().__init__('SAR GPT Analyzer: convert to dB', QgsTask.CanCancel)
        self.processor = processor
        self.input_path = input_path
        self.output_path = output_path
        self.data_type = data_type
        self.band = band
        self.nodata_value = nodata_value
        self.min_threshold = min_threshold
        self.info = None
        self.error = None

    def run(self):
        try:
            def on_progress(percent, message):
                self.setProgress(percent)
                if self.isCanceled():
                    return False
                return True

            self.info = self.processor.process_to_geotiff(
                input_path=self.input_path,
                output_path=self.output_path,
                data_type=self.data_type,
                band=self.band,
                nodata_value=self.nodata_value,
                min_threshold=self.min_threshold,
                progress=on_progress
            )
            return True
        except Exception as exc:
            self.error = exc
            return False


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
        self._task = None
        self._task_handled = False
        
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
            source = layer.source()
            return source.split('|')[0]
        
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
            
            # Enable process button
            self.btn_process.setEnabled(True)
            
            if not self.output_widget.filePath():
                base, _ext = os.path.splitext(input_path)
                self.output_widget.setFilePath(base + '_db.tif')
            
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
    
    def _selected_data_type(self) -> SarDataType:
        """Map combo box index to SarDataType"""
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
        
        input_path = self.get_input_path()
        if not input_path:
            QMessageBox.warning(self, 'Error', 'Please select a raster layer or file')
            return
        
        output_path = self.output_widget.filePath()
        if not output_path:
            QMessageBox.warning(self, 'Error', 'Please specify output file')
            return
        
        if self._task is not None:
            status = self._task.status()
            if status in (QgsTask.Queued, QgsTask.OnHold, QgsTask.Running):
                QMessageBox.warning(self, 'Busy', 'Processing is already running')
                return
        
        data_type = self._selected_data_type()
        band = self.band_spin.value()
        nodata = self.current_metadata.get('nodata')
        threshold = self.threshold_spin.value()
        
        self.tabs.setCurrentWidget(self.tab_log)
        self.log(f'Processing started: {data_type.value} → {output_path}')
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.btn_process.setEnabled(False)
        self.btn_validate.setEnabled(False)
        
        self._task_handled = False
        self._task = SarConvertTask(
            processor=self.processor,
            input_path=input_path,
            output_path=output_path,
            data_type=data_type,
            band=band,
            nodata_value=nodata,
            min_threshold=threshold
        )
        self._task.progressChanged.connect(self._on_task_progress)
        self._task.taskCompleted.connect(self._on_task_completed)
        self._task.taskTerminated.connect(self._on_task_terminated)
        QgsApplication.taskManager().addTask(self._task)

    def _on_task_progress(self, value=0):
        self.progress_bar.setValue(int(value))

    def _on_task_terminated(self):
        if self._task_handled:
            return
        self._task_handled = True
        self._reset_process_ui()
        if self._task is not None and self._task.error is not None:
            self._report_process_error(self._task.error)
        else:
            self.log('Processing cancelled', Qgis.Warning)

    def _on_task_completed(self):
        if self._task_handled:
            return
        self._task_handled = True
        task = self._task
        self._reset_process_ui()
        if task is None:
            return
        if task.error is not None or task.info is None:
            self._report_process_error(task.error or ConversionError('Processing failed'))
            return
        self._finish_success(task.info)

    def _reset_process_ui(self):
        self.progress_bar.setVisible(False)
        self.progress_bar.setValue(0)
        self.btn_process.setEnabled(True)
        self.btn_validate.setEnabled(True)

    def _report_process_error(self, error: Exception):
        message = str(error)
        self.log(f'Processing failed: {message}', Qgis.Critical)
        QMessageBox.critical(self, 'Processing Error', message)

    def _finish_success(self, info: dict):
        output_path = info['output_path']
        self.log(
            f'Export complete: {output_path} | '
            f'{info["formula"]} | '
            f'range [{info["output_min"]:.2f}, {info["output_max"]:.2f}] dB | '
            f'valid {info["valid_pixels"]}/{info["total_pixels"]}',
            Qgis.Success
        )
        
        if self.add_to_canvas_check.isChecked():
            self._add_result_layer(output_path, info)
        
        summary = (
            f'Output: {output_path}\n'
            f'Formula: {info["formula"]}\n'
            f'Range: [{info["output_min"]:.2f}, {info["output_max"]:.2f}] dB\n'
            f'Mean: {info["output_mean"]:.2f} dB\n'
            f'Valid pixels: {info["valid_pixels"]} / {info["total_pixels"]}'
        )
        QMessageBox.information(self, 'Processing complete', summary)

    def _add_result_layer(self, output_path: str, info: dict):
        name = os.path.splitext(os.path.basename(output_path))[0]
        layer = QgsRasterLayer(output_path, name)
        if not layer.isValid():
            self.log(f'Could not load result as a map layer: {output_path}', Qgis.Warning)
            return
        
        try:
            renderer = QgsSingleBandGrayRenderer(layer.dataProvider(), 1)
            enhancement = QgsContrastEnhancement(layer.dataProvider().dataType(1))
            enhancement.setContrastEnhancementAlgorithm(
                QgsContrastEnhancement.StretchToMinimumMaximum
            )
            if info.get('output_min') is not None and info.get('output_max') is not None:
                enhancement.setMinimumValue(info['output_min'])
                enhancement.setMaximumValue(info['output_max'])
            renderer.setContrastEnhancement(enhancement)
            layer.setRenderer(renderer)
        except Exception as exc:
            self.log(f'Could not style result layer: {exc}', Qgis.Warning)
        
        QgsProject.instance().addMapLayer(layer)
        if self.iface is not None:
            self.iface.setActiveLayer(layer)
        layer.triggerRepaint()
        self.log(f'Added layer to map: {name}', Qgis.Success)
