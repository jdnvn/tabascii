# tabascii

<img src="./tabascii.png" width="300" />

Convert images and videos to ASCII art. Uses shape-matching to find the best character for each cell — inspired by [alexharri.com/blog/ascii-rendering](https://alexharri.com/blog/ascii-rendering).

## How it works

Each image cell is divided into a 2×3 grid of sub-regions. The pixel density in each region forms a 6-dimensional shape vector. The character whose pre-computed shape vector most closely matches is chosen for that cell. This produces sharper, more faithful output than simple brightness-mapping.

## Installation

Requires Python 3.11+ and ffmpeg (for video processing).

```bash
# Install ffmpeg
brew install ffmpeg          # macOS
sudo apt install ffmpeg      # Ubuntu/Debian

# Install Python dependencies
pip install -r requirements.txt
```

Or with [uv](https://github.com/astral-sh/uv):

```bash
uv sync
```

## Usage

```bash
python main.py input.png                  # outputs input_ascii.png
python main.py input.mp4 output.mp4       # explicit output path
python main.py photo.jpg --cols 200       # more detail
```

The output path is auto-generated as `<name>_ascii.<ext>` when not specified. The tool detects images vs. videos from the file extension.

## Options

| Option | Default | Description |
|--------|---------|-------------|
| `--cols` | 150 | Number of ASCII columns |
| `--font-size` | 12 | Font size in pixels |
| `--text-color` | `#404040` | Text color (hex) |
| `--bg-color` | `#0a0a0a` | Background color (hex) |
| `--threshold` | 0.15 | Brightness below which a cell becomes a space |
| `--contrast` | 2.0 | Contrast exponent — higher values sharpen detail |
| `--width` | auto | Output width in pixels |
| `--height` | auto | Output height in pixels |
| `--transparent` | off | Transparent background (images only) |
| `--invert` | off | Invert brightness before rendering (images only) |
| `--workers` | CPU − 1 | Parallel workers for video processing |

## Examples

Green-on-black terminal aesthetic:

```bash
python main.py clip.mp4 --text-color "#00ff00" --bg-color "#000000"
```

Transparent PNG for use on a light background:

```bash
python main.py logo.png --transparent --invert --text-color "#000000"
```

High-detail render with larger output:

```bash
python main.py photo.jpg --cols 250 --contrast 3.0 --width 2400
```

## Supported formats

- **Images**: png, jpg, jpeg, gif, bmp, webp, tiff
- **Videos**: mp4, mov, avi, mkv, webm
