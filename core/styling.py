# -*- coding: utf-8 -*-
"""
Layer styling helpers for dB rasters
"""
from qgis.core import (
    QgsContrastEnhancement,
    QgsRasterLayer,
    QgsSingleBandGrayRenderer
)

DEFAULT_LOWER_CUT = 0.02
DEFAULT_UPPER_CUT = 0.98
DEFAULT_SAMPLE_SIZE = 250000


def apply_db_style(
    layer: QgsRasterLayer,
    band: int = 1,
    lower_cut: float = DEFAULT_LOWER_CUT,
    upper_cut: float = DEFAULT_UPPER_CUT,
    sample_size: int = DEFAULT_SAMPLE_SIZE
) -> bool:
    """Render a dB raster as grayscale stretched to a cumulative cut

    SAR backscatter has a long tail, so a plain min/max stretch renders the
    scene almost black; the cumulative cut keeps the useful range visible.

    Args:
        layer: Raster layer to style
        band: Band number to render (1-based)
        lower_cut: Lower cumulative cut fraction
        upper_cut: Upper cumulative cut fraction
        sample_size: Number of pixels sampled to compute the cut

    Returns:
        True when the style was applied
    """
    if layer is None or not layer.isValid():
        return False

    provider = layer.dataProvider()
    minimum, maximum = provider.cumulativeCut(
        band,
        lower_cut,
        upper_cut,
        layer.extent(),
        sample_size
    )

    if minimum is None or maximum is None or minimum >= maximum:
        return False

    enhancement = QgsContrastEnhancement(provider.dataType(band))
    enhancement.setContrastEnhancementAlgorithm(
        QgsContrastEnhancement.StretchToMinimumMaximum
    )
    enhancement.setMinimumValue(minimum)
    enhancement.setMaximumValue(maximum)

    renderer = QgsSingleBandGrayRenderer(provider, band)
    renderer.setContrastEnhancement(enhancement)

    layer.setRenderer(renderer)
    layer.triggerRepaint()
    return True
