# DICOM to Video Converter

Convert DICOM medical imaging series to MP4 videos with multi-planar views (axial, sagittal, and coronal).

## Features

- **Multi-planar reconstruction**: Generates three separate videos showing axial, sagittal, and coronal views
- **XML metadata support**: Automatically reads window/level settings from accompanying XML files
- **Metadata overlay**: Each frame displays patient info, slice number, and windowing parameters
- **Configurable frame rate**: Adjust playback speed via command-line arguments
- **JPEG Lossless support**: Handles compressed DICOM files with automatic decompression

## Installation

This project uses [uv](https://github.com/astral-sh/uv) for dependency management.

```bash
# Install dependencies
uv sync
```

## Usage

### Basic Usage

```bash
uv run dcm-to-gif path/to/dicom/folder
```

This will:

1. Read all DICOM files from the specified folder
2. Load window/level settings from the `Analyses/*.xml` file (if present)
3. Generate three MP4 videos in the `output/` directory:
   - `{folder_name}_axial.mp4` - Top-down slices through the volume
   - `{folder_name}_sagittal.mp4` - Side view slices
   - `{folder_name}_coronal.mp4` - Front view slices

### Custom Frame Rate

```bash
# Slower playback (300ms per frame)
uv run dcm-to-gif path/to/dicom/folder --frame-delay 300

# Faster playback (100ms per frame)
uv run dcm-to-gif path/to/dicom/folder --frame-delay 100
```

### Custom Output Directory

```bash
uv run dcm-to-gif path/to/dicom/folder --output-dir my_videos
```

## Example

```bash
uv run dcm-to-gif data/1.2.250.1.90.3.3794353229.20251202135717.9020.32
```

Output:

```
Loaded windowing from XML: Center=1144.45, Width=4206.9
Found 437 DICOM files
Loaded and sorted 437 DICOM files
Building volume: 559x559x437
Volume built successfully: shape=(437, 559, 559)

Generating videos...
Creating axial video: 437 frames at 5.00 fps
Created output/1.2.250.1.90.3.3794353229.20251202135717.9020.32_axial.mp4
Creating sagittal video: 559 frames at 5.00 fps
Created output/1.2.250.1.90.3.3794353229.20251202135717.9020.32_sagittal.mp4
Creating coronal video: 559 frames at 5.00 fps
Created output/1.2.250.1.90.3.3794353229.20251202135717.9020.32_coronal.mp4

Conversion complete!
```

## Project Structure

```
dcm_to_gif/
├── src/
│   └── dcm_to_gif/
│       ├── __init__.py
│       └── converter.py      # Main conversion logic
├── data/                     # DICOM data (gitignored)
├── output/                   # Generated videos (gitignored)
├── pyproject.toml           # Project configuration
└── README.md
```

## Dependencies

- `pydicom` - DICOM file reading
- `pylibjpeg` + `pylibjpeg-libjpeg` - JPEG Lossless decompression
- `numpy` - Array operations and volume reconstruction
- `Pillow` - Image processing and text overlay
- `opencv-python` - Video encoding

## How It Works

1. **Load DICOM files**: Reads all `.dcm` files from the input folder and sorts them by slice location or instance number
2. **Parse XML metadata**: Extracts window/level settings from the XML file in the `Analyses/` subdirectory
3. **Build 3D volume**: Constructs a 3D numpy array from the sorted DICOM slices
4. **Apply windowing**: Converts Hounsfield units to 8-bit grayscale using the window/level settings
5. **Generate views**: Creates three orthogonal views by slicing through different axes of the volume
6. **Add metadata overlay**: Overlays patient info, slice number, and windowing parameters on each frame
7. **Encode video**: Uses OpenCV to encode frames into MP4 format

## License

MIT
