# tabascii

<img src="./tabascii.png" width="300" />

Convert images and videos to ASCII art. Inspired by https://alexharri.com/blog/ascii-rendering

## Installation

Requires Python 3.11+ and ffmpeg (for video processing).

```bash
# Install ffmpeg (if not already installed)
# macOS
brew install ffmpeg

# Ubuntu/Debian
sudo apt install ffmpeg

# Install Python dependencies
pip install -r requirements.txt
```

Or using [uv](https://github.com/astral-sh/uv):

```bash
uv sync
```

## Usage

```bash
python main.py input.png                     # outputs input_ascii.png
python main.py input.mp4 output.mp4          # explicit output path
python main.py photo.jpg --cols 200          # more detail
```

The tool auto-detects images vs videos from the file extension.

## Options

| Option | Default | Description |
|--------|---------|-------------|
| `--cols` | 150 | Number of ASCII columns |
| `--font-size` | 12 | Font size in pixels |
| `--text-color` | #404040 | Text color (hex) |
| `--bg-color` | #0a0a0a | Background color (hex) |
| `--threshold` | 0.15 | Brightness threshold for space character |
| `--contrast` | 2.0 | Contrast exponent for sharpening details |
| `--width` | auto | Output width in pixels |
| `--height` | auto | Output height in pixels |
| `--transparent` | - | Transparent background (images only) |
| `--invert` | - | Invert brightness (images only) |
| `--workers` | CPU - 1 | Parallel workers (videos only) |

## Examples

Video with custom colors:

```bash
python main.py clip.mp4 --text-color "#00ff00" --bg-color "#000000"
```

Transparent PNG for use on light backgrounds:

```bash
python main.py logo.png --transparent --invert --text-color "#000000"
```

## Supported formats

- **Images**: png, jpg, jpeg, gif, bmp, webp, tiff
- **Videos**: mp4, mov, avi, mkv, webm
