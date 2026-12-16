# -*- coding: utf-8 -*-
"""Headless functional tests for SAR GPT Analyzer (run with python-qgis-ltr)."""
import json
import os
import sys
import traceback
from datetime import datetime, timezone

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_JSON = os.path.join(PLUGIN_DIR, "tests", "_last_run.json")
DATA_DIR = os.path.join(PLUGIN_DIR, "tests", "_fixtures")
os.makedirs(DATA_DIR, exist_ok=True)

# Folder is named QGIS- (invalid package). Load it as sar_gpt_analyzer
# so relative imports in plugin/gui/api work the same way they do in QGIS.
import importlib.util
_spec = importlib.util.spec_from_file_location(
    "sar_gpt_analyzer",
    os.path.join(PLUGIN_DIR, "__init__.py"),
    submodule_search_locations=[PLUGIN_DIR],
)
_pkg = importlib.util.module_from_spec(_spec)
sys.modules["sar_gpt_analyzer"] = _pkg
_spec.loader.exec_module(_pkg)
sys.path.insert(0, PLUGIN_DIR)

from qgis.core import Qgis, QgsApplication

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
qgs = QgsApplication([], False)
qgs.initQgis()

from osgeo import gdal, osr
import numpy as np

from core.exceptions import (
    ConversionError,
    ExportError,
    InvalidBandError,
    NoCRSError,
    NoDataError,
    RasterValidationError,
)
from core.raster_validator import RasterValidator
from core.sar_processor import SarDataType, SarProcessor

gdal.UseExceptions()
results = []


def record(name, ok, detail, extra=None):
    item = {
        "name": name,
        "ok": bool(ok),
        "detail": detail,
    }
    if extra:
        item["extra"] = extra
    results.append(item)
    mark = "PASS" if ok else "FAIL"
    print(f"[{mark}] {name}: {detail}")


def write_gtiff(path, array, epsg=4326, nodata=None, geo=True, crs=True):
    driver = gdal.GetDriverByName("GTiff")
    rows, cols = array.shape
    ds = driver.Create(path, cols, rows, 1, gdal.GDT_Float32)
    if geo:
        ds.SetGeoTransform([30.0, 0.0002, 0.0, 50.0, 0.0, -0.0002])
    if crs:
        srs = osr.SpatialReference()
        srs.ImportFromEPSG(epsg)
        ds.SetProjection(srs.ExportToWkt())
    band = ds.GetRasterBand(1)
    if nodata is not None:
        band.SetNoDataValue(nodata)
    band.WriteArray(array.astype(np.float32))
    band.FlushCache()
    ds = None
    return path


def expect_error(fn, exc_types, name, ok_detail, fail_detail):
    try:
        fn()
        record(name, False, fail_detail)
    except exc_types as e:
        record(name, True, ok_detail.format(error=e))
    except Exception as e:
        record(name, False, f"unexpected {type(e).__name__}: {e}")


try:
    validator = RasterValidator()
    processor = SarProcessor()

    # --- fixtures ---
    rng = np.random.default_rng(42)
    amp = rng.uniform(20.0, 800.0, (64, 64))
    amp[0:4, 0:4] = -9999.0
    amp_path = write_gtiff(
        os.path.join(DATA_DIR, "amplitude.tif"), amp, nodata=-9999.0
    )

    intensity = rng.uniform(5e4, 8e6, (64, 64))
    int_path = write_gtiff(os.path.join(DATA_DIR, "intensity.tif"), intensity)

    db = rng.uniform(-35.0, 5.0, (48, 48))
    db_path = write_gtiff(os.path.join(DATA_DIR, "already_db.tif"), db)

    nocrs_path = write_gtiff(
        os.path.join(DATA_DIR, "no_crs.tif"),
        rng.uniform(10, 100, (16, 16)),
        crs=False,
    )

    all_nodata = np.full((16, 16), -9999.0, dtype=np.float32)
    nodata_path = write_gtiff(
        os.path.join(DATA_DIR, "all_nodata.tif"), all_nodata, nodata=-9999.0
    )

    zeros = np.zeros((16, 16), dtype=np.float32)
    zeros[0, 0] = 12.0
    zeros_path = write_gtiff(os.path.join(DATA_DIR, "mostly_zeros.tif"), zeros)

    # --- plugin import ---
    try:
        from sar_gpt_analyzer.plugin import SarGptAnalyzerPlugin

        record(
            "Import plugin.py",
            SarGptAnalyzerPlugin is not None,
            "SarGptAnalyzerPlugin is available as package sar_gpt_analyzer",
        )
    except Exception as e:
        record("Import plugin.py", False, str(e))
        SarGptAnalyzerPlugin = None

    try:
        from sar_gpt_analyzer import classFactory

        record("classFactory export", callable(classFactory), "classFactory() is exported")
        from unittest.mock import Mock
        iface = Mock()
        iface.mainWindow.return_value = None
        instance = classFactory(iface)
        instance.initGui()
        provider_id = instance.processing_provider.id()
        registry = QgsApplication.processingRegistry()
        loaded = registry.providerById(provider_id) is not None
        instance.unload()
        record("Plugin lifecycle", loaded and registry.providerById(provider_id) is None, provider_id)
        del instance, iface
    except Exception as e:
        record("classFactory export", False, str(e))

    try:
        from sar_gpt_analyzer.processing.provider import SarGptProcessingProvider

        prov = SarGptProcessingProvider()
        record(
            "Processing provider",
            prov.id() == "sargpt" and prov.name() == "SAR GPT Analyzer",
            f"id={prov.id()!r}, name={prov.name()!r}, algorithms={prov.algorithms()}",
        )
    except Exception as e:
        record("Processing provider", False, str(e))

    try:
        from sar_gpt_analyzer.api.openai_client import OpenAIClient

        client = OpenAIClient(api_key="dummy")
        try:
            client.analyze_sar_preview("x.png", {})
            record("OpenAI client placeholder", False, "should raise NotImplementedError")
        except NotImplementedError:
            record(
                "OpenAI client placeholder",
                True,
                "analyze_sar_preview raises NotImplementedError as planned",
            )
    except Exception as e:
        record("OpenAI client placeholder", False, str(e))

    # --- validation ---
    try:
        meta = validator.validate_raster(amp_path, band=1)
        ok = (
            meta["width"] == 64
            and meta["height"] == 64
            and meta["driver"] == "GTiff"
            and meta["epsg"] == "4326"
            and meta["has_negative"] is False
            and meta["nodata_count"] == 16
        )
        record(
            "Validate amplitude GeoTIFF",
            ok,
            f"CRS={meta.get('crs')}, EPSG={meta.get('epsg')}, "
            f"range=[{meta['valid_min']:.2f}, {meta['valid_max']:.2f}], "
            f"valid={meta['valid_percentage']:.1f}%",
            extra={
                "min": meta["valid_min"],
                "max": meta["valid_max"],
                "mean": meta["valid_mean"],
                "valid_pct": meta["valid_percentage"],
                "nodata": meta["nodata_count"],
                "crs": meta.get("crs"),
                "epsg": meta.get("epsg"),
            },
        )
        amp_meta = meta
    except Exception as e:
        amp_meta = None
        record("Validate amplitude GeoTIFF", False, str(e))

    try:
        meta_i = validator.validate_raster(int_path)
        record(
            "Validate intensity GeoTIFF",
            meta_i["valid_max"] > 10000,
            f"range=[{meta_i['valid_min']:.0f}, {meta_i['valid_max']:.0f}], mean={meta_i['valid_mean']:.0f}",
            extra={
                "min": meta_i["valid_min"],
                "max": meta_i["valid_max"],
                "mean": meta_i["valid_mean"],
            },
        )
        int_meta = meta_i
    except Exception as e:
        int_meta = None
        record("Validate intensity GeoTIFF", False, str(e))

    try:
        meta_db = validator.validate_raster(db_path)
        record(
            "Validate dB GeoTIFF",
            meta_db["has_negative"] is True,
            f"range=[{meta_db['valid_min']:.2f}, {meta_db['valid_max']:.2f}] dB, negatives={meta_db['negative_count']}",
            extra={
                "min": meta_db["valid_min"],
                "max": meta_db["valid_max"],
                "mean": meta_db["valid_mean"],
                "negatives": meta_db["negative_count"],
            },
        )
        db_meta = meta_db
    except Exception as e:
        db_meta = None
        record("Validate dB GeoTIFF", False, str(e))

    expect_error(
        lambda: validator.validate_raster(os.path.join(DATA_DIR, "missing.tif")),
        RasterValidationError,
        "Missing file rejected",
        "RasterValidationError: {error}",
        "missing file was accepted",
    )
    expect_error(
        lambda: validator.validate_raster(amp_path, band=9),
        InvalidBandError,
        "Invalid band rejected",
        "InvalidBandError: {error}",
        "band 9 was accepted",
    )
    expect_error(
        lambda: validator.validate_raster(nocrs_path),
        NoCRSError,
        "Raster without CRS rejected",
        "NoCRSError: {error}",
        "raster without CRS was accepted",
    )
    expect_error(
        lambda: validator.validate_raster(nodata_path),
        NoDataError,
        "All-NoData raster rejected",
        "NoDataError: {error}",
        "all-NoData raster was accepted",
    )

    try:
        zmeta = validator.validate_raster(zeros_path)
        record(
            "Mostly-zeros raster warned",
            zmeta["has_zero"] and zmeta["zero_count"] > 0,
            f"zeros={zmeta['zero_count']}, valid_min={zmeta['valid_min']}",
        )
    except Exception as e:
        record("Mostly-zeros raster warned", False, str(e))

    # --- type detection ---
    if amp_meta:
        dt = processor.detect_data_type(
            amp_meta["valid_min"], amp_meta["valid_max"], amp_meta["valid_mean"], amp_meta["has_negative"]
        )
        record("Detect type: amplitude", dt == SarDataType.AMPLITUDE, f"detected={dt.value}")
    if int_meta:
        dt = processor.detect_data_type(
            int_meta["valid_min"], int_meta["valid_max"], int_meta["valid_mean"], int_meta["has_negative"]
        )
        record("Detect type: intensity", dt == SarDataType.INTENSITY, f"detected={dt.value}")
    if db_meta:
        dt = processor.detect_data_type(
            db_meta["valid_min"], db_meta["valid_max"], db_meta["valid_mean"], db_meta["has_negative"]
        )
        record("Detect type: dB", dt == SarDataType.DB, f"detected={dt.value}")

    # --- conversion math ---
    known = np.array([[100.0, 10.0], [1.0, 0.0]], dtype=np.float32)
    out, info = processor.convert_to_db(known, SarDataType.AMPLITUDE, min_threshold=1e-10)
    expected = np.array(
        [20 * np.log10(100), 20 * np.log10(10), 20 * np.log10(1), 20 * np.log10(1e-10)],
        dtype=np.float32,
    )
    got = out.reshape(-1)
    amp_err = float(np.max(np.abs(got - expected)))
    record(
        "Amplitude 20*log10 formula",
        amp_err < 1e-4,
        f"100→{got[0]:.4f} dB (expect 40), 10→{got[1]:.4f} (expect 20), max_err={amp_err:.2e}",
        extra={
            "formula": info["formula"],
            "output_min": info["output_min"],
            "output_max": info["output_max"],
            "output_mean": info["output_mean"],
            "thresholded": info["thresholded_values"],
            "zeros": info["zero_values"],
        },
    )

    known_i = np.array([[10000.0, 100.0]], dtype=np.float32)
    out_i, info_i = processor.convert_to_db(known_i, SarDataType.INTENSITY)
    got_i = out_i.reshape(-1)
    rec_ok = abs(got_i[0] - 40.0) < 1e-4 and abs(got_i[1] - 20.0) < 1e-4
    record(
        "Intensity 10*log10 formula",
        rec_ok,
        f"10000→{got_i[0]:.4f} dB (expect 40), 100→{got_i[1]:.4f} (expect 20)",
        extra={
            "formula": info_i["formula"],
            "output_min": info_i["output_min"],
            "output_max": info_i["output_max"],
        },
    )

    amp_arr = gdal.Open(amp_path).ReadAsArray()
    converted, conv_info = processor.convert_to_db(
        amp_arr, SarDataType.AMPLITUDE, nodata_value=-9999.0
    )
    nodata_ok = np.all(converted[0:4, 0:4] == -9999.0)
    record(
        "NoData preserved on conversion",
        nodata_ok and conv_info["nodata_pixels"] == 16,
        f"nodata_pixels={conv_info['nodata_pixels']}, output=[{conv_info['output_min']:.2f}, {conv_info['output_max']:.2f}] dB",
        extra=conv_info,
    )

    expect_error(
        lambda: processor.convert_to_db(known, SarDataType.DB),
        ConversionError,
        "Double dB conversion blocked",
        "ConversionError: {error}",
        "dB data was converted again",
    )
    expect_error(
        lambda: processor.convert_to_db(known, SarDataType.UNKNOWN),
        ConversionError,
        "UNKNOWN type conversion blocked",
        "ConversionError: {error}",
        "UNKNOWN type was converted",
    )

    empty = np.full((4, 4), -1.0, dtype=np.float32)
    expect_error(
        lambda: processor.convert_to_db(empty, SarDataType.AMPLITUDE, nodata_value=-1.0),
        ConversionError,
        "Empty valid data blocked",
        "ConversionError: {error}",
        "empty array was converted",
    )

    # --- GeoTIFF export ---
    from qgis.core import QgsRasterLayer

    out_amp = os.path.join(DATA_DIR, "amplitude_db.tif")
    if os.path.exists(out_amp):
        os.remove(out_amp)
    info_exp = processor.process_to_geotiff(
        amp_path, out_amp, SarDataType.AMPLITUDE, band=1, nodata_value=-9999.0, tile_size=32
    )
    ds_out = gdal.Open(out_amp)
    arr_out = ds_out.ReadAsArray()
    gt_in = gdal.Open(amp_path).GetGeoTransform()
    gt_out = ds_out.GetGeoTransform()
    proj_out = ds_out.GetProjection()
    nodata_ok = np.all(arr_out[0:4, 0:4] == -9999.0)
    sample = float(arr_out[10, 10])
    src_sample = float(gdal.Open(amp_path).ReadAsArray()[10, 10])
    expected_sample = 20.0 * np.log10(src_sample)
    sample_ok = abs(sample - expected_sample) < 1e-3
    layer = QgsRasterLayer(out_amp, "amplitude_db")
    record(
        "Export amplitude GeoTIFF",
        os.path.exists(out_amp)
        and nodata_ok
        and sample_ok
        and abs(gt_in[0] - gt_out[0]) < 1e-9
        and bool(proj_out)
        and layer.isValid()
        and info_exp["converted"] is True,
        f"wrote {out_amp}, sample {src_sample:.2f}→{sample:.2f} dB "
        f"(expect {expected_sample:.2f}), layer_valid={layer.isValid()}, "
        f"range=[{info_exp['output_min']:.2f}, {info_exp['output_max']:.2f}]",
        extra=info_exp,
    )
    ds_out = None

    out_db = os.path.join(DATA_DIR, "already_db_copy.tif")
    if os.path.exists(out_db):
        os.remove(out_db)
    info_copy = processor.process_to_geotiff(db_path, out_db, SarDataType.DB)
    src_db = gdal.Open(db_path).ReadAsArray()
    copy_db = gdal.Open(out_db).ReadAsArray()
    copy_ok = np.allclose(src_db, copy_db, equal_nan=True)
    record(
        "Export already-dB copy",
        copy_ok and info_copy["converted"] is False,
        f"copy matches source, formula={info_copy['formula']}",
    )

    expect_error(
        lambda: processor.process_to_geotiff(amp_path, amp_path, SarDataType.AMPLITUDE),
        ExportError,
        "Refuse overwrite of input",
        "ExportError: {error}",
        "overwrite of input was allowed",
    )

    import inspect
    from sar_gpt_analyzer.gui.main_dialog import SarGptAnalyzerDialog, SarConvertTask

    src = inspect.getsource(SarGptAnalyzerDialog.process_raster)
    wired = "process_to_geotiff" in inspect.getsource(SarConvertTask) and "addMapLayer" in inspect.getsource(
        SarGptAnalyzerDialog._add_result_layer
    )
    record(
        "GUI Process button",
        wired and "will be implemented" not in src,
        "Process запускает QgsTask: перевод в дБ, GeoTIFF, слой на карту",
    )

    # --- metadata ---
    meta_txt = os.path.join(PLUGIN_DIR, "metadata.txt")
    with open(meta_txt, encoding="utf-8") as f:
        md = f.read()
    record(
        "metadata.txt",
        "name=SAR GPT Analyzer" in md and "version=0.1.0" in md,
        "name=SAR GPT Analyzer, version=0.1.0, experimental=True, min QGIS=3.34",
    )

except Exception:
    record("Harness crash", False, traceback.format_exc())
finally:
    # Release the GDAL-backed layer before QgsApplication tears down providers.
    layer = None

passed = sum(1 for r in results if r["ok"])
failed = sum(1 for r in results if not r["ok"])
payload = {
    "when": datetime.now(timezone.utc).isoformat(),
    "qgis": getattr(Qgis, "QGIS_VERSION", None) or getattr(Qgis, "version", lambda: "unknown")(),
    "plugin": "SAR GPT Analyzer 0.1.0",
    "passed": passed,
    "failed": failed,
    "total": len(results),
    "results": results,
}
with open(OUT_JSON, "w", encoding="utf-8") as f:
    json.dump(payload, f, ensure_ascii=False, indent=2)

print("\nSUMMARY", passed, "passed,", failed, "failed, of", len(results))
print("JSON", OUT_JSON)

qgs.exitQgis()
sys.exit(0 if failed == 0 else 1)
