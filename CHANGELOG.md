# Changelog

All notable changes to SAR GPT Analyzer will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Block-wise dB conversion with GeoTIFF export (`core/db_export.py`), preserving
  georeference, CRS and NoData, written with LZW compression and tiling
- Background conversion via `QgsTask` with progress reporting and cancellation
- Automatic grayscale styling of the result using a 2–98% cumulative cut
- Result layer is added to the map canvas when requested
- Unit tests for conversion and export that run without a QGIS installation

### Changed
- `SarProcessor.convert_to_db` delegates to the QGIS-independent conversion core
- Band selector is limited to the number of bands of the validated raster

### Planned for v0.2.0
- OpenAI GPT-5.6 integration
- Secure API key management
- Preview image generation
- AI analysis with user confirmation
- Structured response parsing
- Report export

### Planned for v0.3.0
- QGIS Processing algorithms
- Batch processing support
- Model Designer integration

## [0.1.0] - 2026-08-29

### Added
- Initial plugin structure
- Raster validation with comprehensive checks:
  - Format verification
  - Georeference validation
  - CRS verification
  - Band metadata extraction
  - Value range analysis
  - NoData handling
- SAR data type detection (amplitude/intensity/dB)
- Amplitude to dB conversion (20*log10)
- Intensity to dB conversion (10*log10)
- Protection against double dB conversion
- Zero and negative value handling
- Configurable minimum threshold
- Main dialog with tabbed interface:
  - Input data selection
  - Preprocessing configuration
  - Log viewer
- Layer and file selection
- Basic error handling and logging
- Project documentation (README, LICENSE, CHANGELOG)
- .gitignore for secure development

### Security
- Placeholder for API key management (will use QGIS Auth Manager)
- No hardcoded secrets
- Secure logging (no sensitive data in logs)

### Known Issues
- GeoTIFF export not yet implemented
- Preview generation not yet implemented
- Processing algorithms not yet implemented
- AI integration not yet implemented
- No automated tests yet

### Technical Details
- QGIS minimum version: 3.34
- Python 3.9+
- Dependencies: PyQGIS, GDAL, NumPy (all included with QGIS)

## [0.0.1] - 2026-08-29

### Added
- Project initialization
- Directory structure
- Basic plugin metadata

---

## Version Numbering

- **Major version (1.x.x)**: Breaking changes, major feature additions
- **Minor version (x.1.x)**: New features, non-breaking changes
- **Patch version (x.x.1)**: Bug fixes, minor improvements

## Release Notes Template

```markdown
## [X.Y.Z] - YYYY-MM-DD

### Added
- New features

### Changed
- Changes in existing functionality

### Deprecated
- Soon-to-be removed features

### Removed
- Removed features

### Fixed
- Bug fixes

### Security
- Security-related changes
```
