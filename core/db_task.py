# -*- coding: utf-8 -*-
"""
Background task for dB conversion
"""
from typing import Any, Dict, Optional

from qgis.core import QgsTask, Qgis, QgsMessageLog

from .sar_processor import SarDataType, SarProcessor


class ConvertToDbTask(QgsTask):
    """Convert a SAR raster band to dB in the background

    The task keeps the QGIS interface responsive on large scenes and supports
    cancellation from the task manager.
    """

    def __init__(
        self,
        description: str,
        input_path: str,
        output_path: str,
        data_type: SarDataType,
        band: int = 1,
        min_threshold: float = 1e-10
    ):
        """Initialize task

        Args:
            description: Task description shown in the QGIS task manager
            input_path: Path to the source raster
            output_path: Path of the GeoTIFF to create
            data_type: Type of input data (AMPLITUDE or INTENSITY)
            band: Band number to convert (1-based)
            min_threshold: Minimum positive value threshold for log conversion
        """
        super().__init__(description, QgsTask.CanCancel)
        self.input_path = input_path
        self.output_path = output_path
        self.data_type = data_type
        self.band = band
        self.min_threshold = min_threshold
        self.processor = SarProcessor()
        self.result_info: Optional[Dict[str, Any]] = None
        self.exception: Optional[Exception] = None

    def run(self) -> bool:
        """Run the conversion

        Returns:
            True when the output was written successfully
        """
        try:
            self.result_info = self.processor.convert_raster_to_db(
                self.input_path,
                self.output_path,
                self.data_type,
                band=self.band,
                min_threshold=self.min_threshold,
                progress_callback=self.setProgress,
                is_canceled=self.isCanceled
            )
        except Exception as e:
            self.exception = e
            return False

        return not self.result_info.get('canceled', False)

    def finished(self, result: bool):
        """Report the outcome to the QGIS log

        Args:
            result: Whether run() succeeded
        """
        if result:
            QgsMessageLog.logMessage(
                f'dB conversion finished: {self.output_path}',
                'SAR GPT Analyzer',
                Qgis.Success
            )
        elif self.exception is not None:
            QgsMessageLog.logMessage(
                f'dB conversion failed: {self.exception}',
                'SAR GPT Analyzer',
                Qgis.Critical
            )
        else:
            QgsMessageLog.logMessage(
                'dB conversion canceled',
                'SAR GPT Analyzer',
                Qgis.Warning
            )
