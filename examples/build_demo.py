# -*- coding: utf-8 -*-
"""Build a small annotated SAR demo scene and a QGIS project."""
import json
import math
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from qgis.core import QgsApplication

qgs = QgsApplication([], False)
qgs.initQgis()

import numpy as np
from osgeo import gdal, osr
from qgis.core import (
    QgsContrastEnhancement,
    QgsCoordinateReferenceSystem,
    QgsFeature,
    QgsField,
    QgsFillSymbol,
    QgsGeometry,
    QgsMarkerSymbol,
    QgsPalLayerSettings,
    QgsProject,
    QgsRasterLayer,
    QgsRectangle,
    QgsSingleBandGrayRenderer,
    QgsTextBufferSettings,
    QgsTextFormat,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
)
from qgis.PyQt.QtCore import QVariant
from qgis.PyQt.QtGui import QColor, QFont

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(PLUGIN_DIR))
sys.path.insert(0, PLUGIN_DIR)

OUT = os.path.join(PLUGIN_DIR, "examples", "demo_sar")
os.makedirs(OUT, exist_ok=True)

# Novorossiysk bay-ish, WGS84. Pixel ~11 m.
ORIGIN_X = 37.78
ORIGIN_Y = 44.73
PX = 0.00012
WIDTH, HEIGHT = 480, 360

rng = np.random.default_rng(7)


def to_xy(col, row):
    return ORIGIN_X + col * PX, ORIGIN_Y - row * PX


def add_blob(arr, col, row, sigma, value):
    h, w = arr.shape
    yy, xx = np.ogrid[:h, :w]
    blob = np.exp(-((xx - col) ** 2 + (yy - row) ** 2) / (2 * sigma ** 2))
    arr += value * blob


# --- simulated amplitude ---
yy, xx = np.ogrid[:HEIGHT, :WIDTH]
# curved coastline: land on the right
coast = 220 + 70 * np.sin((yy - 180) / 55.0)
land = xx > coast
water = ~land

amp = np.zeros((HEIGHT, WIDTH), dtype=np.float32)
# speckle-ish water (dark) and land (brighter)
amp[water] = rng.gamma(2.2, 12.0, size=int(np.sum(water)))
amp[land] = rng.gamma(3.5, 55.0, size=int(np.sum(land)))

# urban cluster on the cape
urban = land & (xx > 340) & (yy > 80) & (yy < 240)
amp[urban] *= rng.uniform(1.4, 3.8, size=int(np.sum(urban)))

# breakwater / pier
for c in range(180, 280):
    r = int(200 + 0.08 * (c - 180))
    if 0 <= r < HEIGHT:
        amp[r - 1 : r + 2, c] = rng.uniform(900, 1600, size=amp[r - 1 : r + 2, c].shape)

# three ships = bright point targets (corner reflectors)
ships = [
    (140, 120, "Судно A", "Яркая точка: металл даёт сильный обратный сигнал (уголковый отражатель)."),
    (165, 210, "Судно B", "На амплитуде это тысячи единиц, в дБ — компактное пятно ~60 дБ."),
    (110, 265, "Судно C", "На фоне тёмной воды цель видна сразу: контраст вода/металл очень большой."),
]
for col, row, _name, _note in ships:
    add_blob(amp, col, row, 2.2, 4500)
    add_blob(amp, col, row, 1.1, 2500)

amp = np.clip(amp, 1.0, None)
amp[0:8, 0:8] = -9999  # NoData patch

amp_path = os.path.join(OUT, "amplitude.tif")
driver = gdal.GetDriverByName("GTiff")
ds = driver.Create(amp_path, WIDTH, HEIGHT, 1, gdal.GDT_Float32, options=["COMPRESS=LZW"])
ds.SetGeoTransform([ORIGIN_X, PX, 0, ORIGIN_Y, 0, -PX])
srs = osr.SpatialReference()
srs.ImportFromEPSG(4326)
ds.SetProjection(srs.ExportToWkt())
band = ds.GetRasterBand(1)
band.SetNoDataValue(-9999)
band.SetDescription("SAR amplitude (simulated)")
band.WriteArray(amp)
ds = None

# dB product
from core.sar_processor import SarProcessor, SarDataType

db_path = os.path.join(OUT, "amplitude_db.tif")
processor = SarProcessor()
info = processor.process_to_geotiff(
    amp_path, db_path, SarDataType.AMPLITUDE, nodata_value=-9999.0
)

# --- explanation points ---
notes_path = os.path.join(OUT, "notes.geojson")
notes = {
    "type": "FeatureCollection",
    "name": "notes",
    "crs": {"type": "name", "properties": {"name": "EPSG:4326"}},
    "features": [],
}


def add_note(col, row, title, text, kind):
    x, y = to_xy(col, row)
    notes["features"].append(
        {
            "type": "Feature",
            "properties": {"title": title, "text": text, "kind": kind},
            "geometry": {"type": "Point", "coordinates": [x, y]},
        }
    )


add_note(
    90,
    80,
    "Вода",
    "Тёмная: гладкая поверхность отражает сигнал в сторону от антенны. Это не «пустой» растр — это слабый backscatter.",
    "water",
)
add_note(
    360,
    160,
    "Город / берег",
    "Светлее воды: здания и рельеф дают диффузное и двойное отражение. Крап — спекл, типичный для SAR.",
    "land",
)
add_note(
    230,
    198,
    "Мол / пирс",
    "Линейная яркая конструкция: длинный металлический/каменный край работает как отражатель.",
    "pier",
)
for col, row, name, text in ships:
    add_note(col, row, name, text, "ship")
add_note(
    40,
    20,
    "Зачем дБ",
    "Амплитуда здесь от единиц до тысяч. dB = 20·log10(A) сжимает диапазон: вода ~20 дБ, суда ~60 дБ. Так смотрят РЛИ.",
    "db",
)

with open(notes_path, "w", encoding="utf-8") as f:
    json.dump(notes, f, ensure_ascii=False, indent=2)

# --- QGIS project ---
project = QgsProject.instance()
project.clear()
project.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
project.setTitle("Демо SAR: бухта, суда, перевод в дБ")

amp_layer = QgsRasterLayer(amp_path, "1. Амплитуда (как пришло с сенсора)")
db_layer = QgsRasterLayer(db_path, "2. То же в дБ (после Process)")
notes_layer = QgsVectorLayer(notes_path, "3. Пояснения — кликните объект", "ogr")

for ras, vmin, vmax in (
    (amp_layer, 10.0, 800.0),
    (db_layer, 15.0, 62.0),
):
    renderer = QgsSingleBandGrayRenderer(ras.dataProvider(), 1)
    enh = QgsContrastEnhancement(ras.dataProvider().dataType(1))
    enh.setContrastEnhancementAlgorithm(QgsContrastEnhancement.StretchToMinimumMaximum)
    enh.setMinimumValue(vmin)
    enh.setMaximumValue(vmax)
    renderer.setContrastEnhancement(enh)
    ras.setRenderer(renderer)

# point style by kind is overkill — one marker + labels
notes_layer.renderer().setSymbol(
    QgsMarkerSymbol.createSimple(
        {"name": "circle", "color": "255,210,70,220", "size": "3.2", "outline_color": "20,30,40"}
    )
)

pal = QgsPalLayerSettings()
pal.fieldName = "title"
pal.enabled = True
fmt = QgsTextFormat()
fmt.setFont(QFont("Segoe UI", 10))
fmt.setSize(10)
fmt.setColor(QColor(255, 255, 255))
buf = QgsTextBufferSettings()
buf.setEnabled(True)
buf.setSize(1.2)
buf.setColor(QColor(20, 30, 40))
fmt.setBuffer(buf)
pal.setFormat(fmt)
notes_layer.setLabelsEnabled(True)
notes_layer.setLabeling(QgsVectorLayerSimpleLabeling(pal))
notes_layer.setMapTipTemplate(
    "<b>[% title %]</b><br/>[% text %]"
)

# add dB first so amplitude can sit under if both on; user should see amplitude + notes
project.addMapLayer(amp_layer)
project.addMapLayer(db_layer)
project.addMapLayer(notes_layer)
node = project.layerTreeRoot().findLayer(db_layer.id())
if node is not None:
    node.setItemVisibilityChecked(False)

extent = QgsRectangle(ORIGIN_X, ORIGIN_Y - HEIGHT * PX, ORIGIN_X + WIDTH * PX, ORIGIN_Y)
try:
    project.viewSettings().setDefaultViewExtent(extent)
except Exception:
    pass

qgz = os.path.join(OUT, "demo_sar.qgz")
ok = project.write(qgz)

readme = os.path.join(OUT, "KAK_SMOTRET.txt")
with open(readme, "w", encoding="utf-8") as f:
    f.write(
        "Демо SAR GPT Analyzer\n"
        "=====================\n\n"
        "Это не настоящий снимок спутника, а учебная сцена: бухта, берег, пирс и три судна.\n\n"
        "Слои в проекте demo_sar.qgz:\n"
        "  1. Амплитуда — линейные значения, как часто приходят сырые SLC/GRD после калибровки.\n"
        "     Вода тёмная, металл почти белый. Динамический диапазон огромный.\n"
        "  2. То же в дБ — результат кнопки Process: dB = 20 × log10(амплитуда).\n"
        "     Слой выключен: включите его в панели слоёв и сравните с амплитудой.\n"
        "  3. Пояснения — подписи на карте. Наведите курсор (Map Tips) или читайте подписи.\n\n"
        "Что сделать в плагине:\n"
        "  Растр → SAR GPT Analyzer → слой «1. Амплитуда» → Validate Raster → Process.\n"
        "  Тип данных должен определиться как Amplitude. Выход: рядом файл *_db.tif.\n\n"
        f"Статистика перевода в дБ:\n"
        f"  формула: {info['formula']}\n"
        f"  диапазон: {info['output_min']:.1f} … {info['output_max']:.1f} дБ\n"
        f"  среднее: {info['output_mean']:.1f} дБ\n"
        f"  валидных пикселей: {info['valid_pixels']} из {info['total_pixels']}\n"
    )

print("AMP", amp_path)
print("DB", db_path)
print("NOTES", notes_path)
print("QGZ", qgz, "ok=", ok)
print("RANGE_DB", info["output_min"], info["output_max"])

qgs.exitQgis()
