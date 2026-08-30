# SAR GPT Analyzer

QGIS plugin for preprocessing SAR (Synthetic Aperture Radar) raster imagery and generating AI-assisted interpretations with OpenAI GPT-5.6.

## ⚠️ Important Disclaimers

1. **AI Analysis is Preliminary**: GPT-5.6 provides preliminary interpretations based on visual analysis of preview images. All AI results are hypotheses that **require verification by a qualified specialist**.

2. **GIS Processing is Authoritative**: All mathematical GIS operations (coordinate transformations, area calculations, radiometric conversions) are performed by QGIS/GDAL, not by AI.

3. **User Confirmation Required**: The plugin will never send data to OpenAI without explicit user confirmation. You will see exactly what data is being transmitted before any API call.

4. **OpenAI API Costs**: Using OpenAI API may incur costs. Users must obtain and configure their own API key. The plugin authors are not responsible for any API usage charges.

5. **No Automatic Detection**: The AI does not perform automatic object detection or classification. It provides observations and suggests areas for further GIS analysis.

## Features

### Core GIS Processing (v0.1.0)

- ✅ **SAR Raster Validation**
  - Format verification (GeoTIFF, VRT, IMG, etc.)
  - Georeference and CRS validation
  - Data type detection (amplitude, intensity, dB)
  - NoData handling
  - Statistical analysis

- ✅ **Amplitude/Intensity to dB Conversion**
  - Correct formula selection (20*log10 for amplitude, 10*log10 for intensity)
  - Protection against double conversion
  - Zero and negative value handling
  - Configurable minimum threshold
  - Detailed conversion reporting

- 🚧 **GIS Operations** (In Progress)
  - Band selection
  - Clipping by extent or polygon
  - Reprojection
  - Resampling
  - Resolution adjustment

- ✅ **Export and Visualization**
  - GeoTIFF export with LZW compression and tiling
  - Block-wise processing in a background task (cancellable, with progress)
  - Georeference, CRS and NoData preservation
  - Automatic grayscale styling with 2–98% cumulative cut
  - Conversion statistics in the log
  - 🚧 Preview generation (PNG/JPEG)

### AI Integration (Planned)

- 📋 **OpenAI GPT-5.6 Integration** (Coming Soon)
  - Secure API key management via QGIS Authentication Manager
  - Preview image analysis
  - Structured interpretation responses
  - Confidence scoring
  - Limitation awareness

- 📋 **Processing Algorithms** (Coming Soon)
  - QGIS Processing Toolbox integration
  - Batch processing support
  - Model Designer compatibility

## Installation

### Requirements

- QGIS 3.34 or later
- Python packages (included with QGIS):
  - PyQGIS
  - GDAL/OGR
  - NumPy
  - PyQt5/PyQt6

### From ZIP

1. Download the latest release ZIP from [Releases](https://github.com/YOUR_USERNAME/radar-qgis-plugin/releases)
2. Open QGIS
3. Go to `Plugins` → `Manage and Install Plugins` → `Install from ZIP`
4. Select the downloaded ZIP file
5. Enable the plugin

### From Source (Development)

```bash
git clone https://github.com/YOUR_USERNAME/radar-qgis-plugin.git
cd radar-qgis-plugin
# Copy to QGIS plugins directory
# Windows: %APPDATA%\QGIS\QGIS3\profiles\default\python\plugins\
# Linux: ~/.local/share/QGIS/QGIS3/profiles/default/python/plugins/
# macOS: ~/Library/Application Support/QGIS/QGIS3/profiles/default/python/plugins/
```

## Usage

### Basic Workflow

1. **Load SAR Raster**
   - Open the plugin: `Raster` → `SAR GPT Analyzer`
   - Select a raster layer from QGIS or browse to a file
   - Choose the band to process
   - Click `Validate Raster`

2. **Configure Preprocessing**
   - Select data type: `Amplitude`, `Intensity`, or `Already in dB`
   - Adjust minimum threshold if needed (default: 1e-10)
   - Specify output file path
   - Choose whether to add result to map canvas

3. **Process**
   - Click `Process` to convert to dB and export
   - Monitor progress in the log tab
   - Review conversion statistics

4. **AI Analysis** (Coming in v0.2.0)
   - Review preview and metadata
   - Confirm data transmission to OpenAI
   - Enter optional question or context
   - Receive preliminary interpretation
   - Export report

### Data Type Selection

**Critical**: Choose the correct input data type:

- **Amplitude**: Linear amplitude values (typical range: 0-10,000)
  - Formula: `dB = 20 × log₁₀(amplitude)`
  
- **Intensity**: Power/intensity values (typical range: 0-100,000,000)
  - Formula: `dB = 10 × log₁₀(intensity)`
  
- **Already in dB**: Data is already in decibel scale (typical range: -60 to +20)
  - No conversion will be applied

The plugin will suggest a data type based on value range, but **user confirmation is required**.

## Supported Formats

### Tested Formats

- GeoTIFF (`.tif`, `.tiff`)
- ERDAS Imagine (`.img`)
- VRT (`.vrt`)

### Experimental Support

- HDF5 (`.h5`, `.hdf5`) - requires subdataset specification
- NetCDF (`.nc`) - requires subdataset specification

**Note**: For complex multi-subdataset formats (HDF5, NetCDF), manual subdataset selection may be required.

## OpenAI API Configuration

### Obtaining API Key

1. Create an account at [OpenAI Platform](https://platform.openai.com/)
2. Navigate to API Keys section
3. Generate a new API key
4. **Keep this key secure** - treat it like a password

### Configuration (Coming in v0.2.0)

The plugin will support API key configuration via:

1. **QGIS Authentication Manager** (Recommended)
   - Settings → Options → Authentication
   - Create new authentication configuration
   - Plugin will use this configuration

2. **Environment Variable** (Alternative)
   ```bash
   export OPENAI_API_KEY="your-key-here"
   ```

**Security Warning**: Never commit API keys to version control or share them publicly.

## Architecture

### Module Structure

```
sar_gpt_analyzer/
├── core/              # Core GIS processing
│   ├── raster_validator.py    # Input validation
│   ├── sar_processor.py        # dB conversion (QGIS-aware facade)
│   ├── db_export.py            # Block-wise conversion and GeoTIFF export
│   ├── db_task.py              # Background QgsTask
│   ├── styling.py              # Layer styling for dB rasters
│   ├── preview_generator.py    # Preview creation
│   └── exceptions.py           # Custom exceptions
├── gui/               # User interface
│   ├── main_dialog.py          # Main window
│   └── settings_dialog.py      # Settings
├── processing/        # QGIS Processing algorithms
│   ├── provider.py             # Processing provider
│   └── *_algorithm.py          # Individual algorithms
├── api/               # External API integration
│   ├── openai_client.py        # OpenAI API wrapper
│   ├── prompt_builder.py       # Prompt construction
│   └── response_parser.py      # Response parsing
└── tests/             # Unit and integration tests
```

### Separation of Concerns

**QGIS/GDAL Responsibilities:**
- Reading raster data
- Validating georeferencing
- Mathematical transformations (dB conversion, reprojection)
- Area/distance calculations
- Statistical analysis
- Export operations

**GPT-5.6 Responsibilities:**
- Visual description of preview images
- Pattern observation
- Hypothesis generation
- Explanation of statistics in plain language
- Suggesting further GIS analysis steps

**GPT-5.6 Does NOT:**
- Replace GIS calculations
- Perform radiometric calibration
- Measure areas or distances
- Detect objects with certainty
- Make authoritative classifications

## Development

### Running Tests

```bash
# Unit tests
python -m pytest tests/

# With coverage
python -m pytest --cov=sar_gpt_analyzer tests/
```

`tests/test_db_export.py` covers the conversion and export logic and needs only
GDAL and NumPy, so it runs outside of QGIS. Tests that touch PyQGIS require a
QGIS Python environment.

### Code Style

- Follow PEP 8
- Use type hints where applicable
- Document all public functions
- Keep functions focused and testable

### Building Release ZIP

```bash
# TODO: Add build script
```

## Roadmap

### v0.1.0 (Current) - Core Validation ✅
- [x] Plugin structure
- [x] Raster validation
- [x] dB conversion (amplitude/intensity)
- [x] Basic GUI
- [x] GeoTIFF export
- [ ] Preview generation
- [ ] Basic documentation

### v0.2.0 - AI Integration 📋
- [ ] OpenAI API client
- [ ] Secure API key management
- [ ] Preview analysis
- [ ] Structured responses
- [ ] User confirmation workflow
- [ ] Export reports

### v0.3.0 - Processing Algorithms 📋
- [ ] Processing Provider
- [ ] Validate algorithm
- [ ] Convert to dB algorithm
- [ ] Clip/Reproject algorithm
- [ ] GPT Analysis algorithm
- [ ] Batch processing

### v1.0.0 - Production Release 📋
- [ ] Complete test coverage
- [ ] User documentation
- [ ] Example workflows
- [ ] Performance optimization
- [ ] Multi-language support
- [ ] Official QGIS plugin repository submission

### Future Enhancements 💡
- Speckle filtering
- Polarimetric decomposition
- Change detection (multi-temporal)
- Custom AI model integration
- SNAP/ISCE integration

## Contributing

Contributions are welcome! Please:

1. Fork the repository
2. Create a feature branch
3. Add tests for new functionality
4. Ensure all tests pass
5. Submit a pull request

## License

[Specify License - e.g., GPL-3.0]

## Citation

If you use this plugin in your research, please cite:

```
[Citation format to be determined]
```

## Support

- **Issues**: [GitHub Issues](https://github.com/YOUR_USERNAME/radar-qgis-plugin/issues)
- **Discussions**: [GitHub Discussions](https://github.com/YOUR_USERNAME/radar-qgis-plugin/discussions)
- **Documentation**: [Wiki](https://github.com/YOUR_USERNAME/radar-qgis-plugin/wiki)

## Acknowledgments

- QGIS Development Team
- GDAL/OGR Contributors
- OpenAI for GPT API
- SAR processing community

## Disclaimer

This plugin is provided "as is" without warranty of any kind. Users are responsible for:
- Validating all results
- Understanding SAR data characteristics
- Verifying AI-generated interpretations
- Complying with data usage licenses
- Managing OpenAI API costs

**For operational or critical applications, always verify results with domain experts and authoritative GIS analysis.**
