#!/usr/bin/env python3
"""
Convert images and videos to ASCII art.

Renders media as ASCII characters using shape-matching to find the best
character for each cell, producing high-quality ASCII art output.
"""

import argparse
import subprocess
import sys
from multiprocessing import Pool, cpu_count
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ASCII_CHARS = " .`'^\",:;!i|Il><~+_-?][}{1)(tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$"
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm"}

# Global variables for worker processes (initialized via worker_init)
_worker_font = None
_worker_char_vectors = None
_worker_params = None


def compute_character_shape_vectors(
    chars: str, cell_width: int, cell_height: int, font: ImageFont.FreeTypeFont
) -> np.ndarray:
    """
    Pre-compute shape vectors for each character (6D: 2 cols × 3 rows).
    Returns a NumPy array of shape (num_chars, 6) for vectorized operations.
    """
    vectors = []

    regions = [
        (0, 0, cell_width // 2, cell_height // 3),  # top-left
        (cell_width // 2, 0, cell_width, cell_height // 3),  # top-right
        (0, cell_height // 3, cell_width // 2, 2 * cell_height // 3),  # mid-left
        (cell_width // 2, cell_height // 3, cell_width, 2 * cell_height // 3),  # mid-right
        (0, 2 * cell_height // 3, cell_width // 2, cell_height),  # bot-left
        (cell_width // 2, 2 * cell_height // 3, cell_width, cell_height),  # bot-right
    ]

    for char in chars:
        img = Image.new("L", (cell_width, cell_height), color=0)
        draw = ImageDraw.Draw(img)
        draw.text((0, 0), char, fill=255, font=font)

        pixels = np.array(img) / 255.0

        vector = []
        for x1, y1, x2, y2 in regions:
            region = pixels[y1:y2, x1:x2]
            density = region.mean() if region.size > 0 else 0
            vector.append(density)

        vectors.append(vector)

    vectors = np.array(vectors, dtype=np.float32)
    max_components = vectors.max(axis=0)
    max_components[max_components == 0] = 1
    vectors = vectors / max_components

    return vectors


def frame_to_ascii_vectorized(
    frame: np.ndarray,
    cols: int,
    rows: int,
    char_vectors: np.ndarray,
    chars: str,
    threshold: float = 0.15,
    contrast_exponent: float = 2.0,
    invert: bool = False,
) -> str:
    """Convert a frame to ASCII text using vectorized NumPy operations."""
    if len(frame.shape) == 3:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    else:
        gray = frame

    sample_width = cols * 2
    sample_height = rows * 3
    resized = cv2.resize(gray, (sample_width, sample_height)).astype(np.float32) / 255.0
    
    if invert:
        resized = 1.0 - resized

    samples = np.zeros((rows, cols, 6), dtype=np.float32)
    samples[:, :, 0] = resized[0::3, 0::2][:rows, :cols]
    samples[:, :, 1] = resized[0::3, 1::2][:rows, :cols]
    samples[:, :, 2] = resized[1::3, 0::2][:rows, :cols]
    samples[:, :, 3] = resized[1::3, 1::2][:rows, :cols]
    samples[:, :, 4] = resized[2::3, 0::2][:rows, :cols]
    samples[:, :, 5] = resized[2::3, 1::2][:rows, :cols]

    flat_samples = samples.reshape(-1, 6)
    max_brightness = flat_samples.max(axis=1)
    
    if contrast_exponent > 1:
        cell_max = flat_samples.max(axis=1, keepdims=True)
        cell_max[cell_max == 0] = 1
        normalized = flat_samples / cell_max
        flat_samples = np.power(normalized, contrast_exponent) * cell_max

    diff = flat_samples[:, np.newaxis, :] - char_vectors[np.newaxis, :, :]
    distances = np.sum(diff ** 2, axis=2)
    best_indices = np.argmin(distances, axis=1)
    best_indices[max_brightness < threshold] = 0  # space for dark cells

    char_array = np.array(list(chars))
    result_chars = char_array[best_indices]
    result_grid = result_chars.reshape(rows, cols)
    lines = [''.join(row) for row in result_grid]
    
    return '\n'.join(lines)


def render_ascii_to_image(
    ascii_text: str,
    output_width: int,
    output_height: int,
    font: ImageFont.FreeTypeFont,
    font_size: int,
    text_color: tuple[int, int, int] | tuple[int, int, int, int],
    bg_color: tuple[int, int, int] | tuple[int, int, int, int],
    transparent: bool = False,
) -> Image.Image:
    """Render ASCII text to an image."""
    if transparent:
        img = Image.new("RGBA", (output_width, output_height), color=(0, 0, 0, 0))
        if len(text_color) == 3:
            text_color = (*text_color, 255)
    else:
        img = Image.new("RGB", (output_width, output_height), color=bg_color)
    draw = ImageDraw.Draw(img)

    y = 0
    for line in ascii_text.split("\n"):
        draw.text((0, y), line, fill=text_color, font=font)
        y += font_size

    return img


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    """Convert hex color to RGB tuple."""
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i : i + 2], 16) for i in (0, 2, 4))


def get_monospace_font(size: int) -> ImageFont.FreeTypeFont:
    """Get a monospace font, falling back to default if needed."""
    font_paths = [
        "/System/Library/Fonts/Menlo.ttc",  # macOS
        "/System/Library/Fonts/Monaco.ttf",  # macOS fallback
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",  # Linux
        "/usr/share/fonts/TTF/DejaVuSansMono.ttf",  # Arch Linux
        "C:\\Windows\\Fonts\\consola.ttf",  # Windows
    ]

    for path in font_paths:
        if Path(path).exists():
            return ImageFont.truetype(path, size)

    return ImageFont.load_default()


def worker_init(font_size: int, cell_width: int, cell_height: int, params: dict):
    """Initialize worker process with font and character vectors."""
    global _worker_font, _worker_char_vectors, _worker_params
    _worker_font = get_monospace_font(font_size)
    _worker_char_vectors = compute_character_shape_vectors(
        ASCII_CHARS, cell_width, cell_height, _worker_font
    )
    _worker_params = params


def convert_image(
    input_path: str,
    output_path: str,
    cols: int = 150,
    font_size: int = 12,
    text_color: str = "#404040",
    bg_color: str = "#0a0a0a",
    threshold: float = 0.15,
    contrast_exponent: float = 2.0,
    output_width: int | None = None,
    output_height: int | None = None,
    transparent: bool = False,
    invert: bool = False,
):
    """Convert an image to ASCII-rendered image."""
    print(f"Opening image: {input_path}")
    img = Image.open(input_path)
    if img.mode != "RGB":
        img = img.convert("RGB")
    
    font = get_monospace_font(font_size)
    test_img = Image.new("L", (100, 100))
    test_draw = ImageDraw.Draw(test_img)
    bbox = test_draw.textbbox((0, 0), "M", font=font)
    char_width = bbox[2] - bbox[0]
    char_height = font_size
    
    img_width, img_height = img.size
    aspect_ratio = img_height / img_width
    rows = int(cols * aspect_ratio * 0.5)
    
    if output_width is None:
        output_width = cols * char_width
    if output_height is None:
        output_height = rows * char_height
    output_width = output_width + (output_width % 2)
    output_height = output_height + (output_height % 2)
    
    text_rgb = hex_to_rgb(text_color)
    bg_rgb = hex_to_rgb(bg_color)
    
    print(f"Image: {img_width}x{img_height}")
    print(f"ASCII grid: {cols}x{rows} characters")
    print(f"Output: {output_width}x{output_height}")
    
    char_vectors = compute_character_shape_vectors(
        ASCII_CHARS, char_width, char_height, font
    )
    
    img_array = np.array(img)
    
    ascii_text = frame_to_ascii_vectorized(
        img_array,
        cols,
        rows,
        char_vectors,
        ASCII_CHARS,
        threshold,
        contrast_exponent,
        invert=invert,
    )

    output_img = render_ascii_to_image(
        ascii_text,
        output_width,
        output_height,
        font,
        font_size,
        text_rgb,
        bg_rgb,
        transparent=transparent,
    )
    output_img.save(output_path)
    print(f"Image saved to: {output_path}")


def process_frame(frame: np.ndarray) -> bytes:
    """Process a single frame in a worker process. Returns raw RGB bytes."""
    global _worker_font, _worker_char_vectors, _worker_params
    
    params = _worker_params

    ascii_text = frame_to_ascii_vectorized(
        frame,
        params["cols"],
        params["rows"],
        _worker_char_vectors,
        ASCII_CHARS,
        params["threshold"],
        params["contrast_exponent"],
    )

    img = render_ascii_to_image(
        ascii_text,
        params["output_width"],
        params["output_height"],
        _worker_font,
        params["font_size"],
        params["text_rgb"],
        params["bg_rgb"],
    )
    
    return img.tobytes()


def convert_video(
    input_path: str,
    output_path: str,
    cols: int = 150,
    font_size: int = 12,
    text_color: str = "#404040",
    bg_color: str = "#0a0a0a",
    threshold: float = 0.15,
    contrast_exponent: float = 2.0,
    output_width: int | None = None,
    output_height: int | None = None,
    workers: int | None = None,
):
    """Convert a video to ASCII-rendered video using parallel processing."""
    print(f"Opening video: {input_path}")

    cap = cv2.VideoCapture(input_path)
    if not cap.isOpened():
        raise ValueError(f"Could not open video: {input_path}")

    fps = cap.get(cv2.CAP_PROP_FPS)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    video_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    video_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    print(f"Video: {video_width}x{video_height} @ {fps}fps, {total_frames} frames")

    font = get_monospace_font(font_size)
    test_img = Image.new("L", (100, 100))
    test_draw = ImageDraw.Draw(test_img)
    bbox = test_draw.textbbox((0, 0), "M", font=font)
    char_width = bbox[2] - bbox[0]
    char_height = font_size

    aspect_ratio = video_height / video_width
    rows = int(cols * aspect_ratio * 0.5)

    if output_width is None:
        output_width = cols * char_width
    if output_height is None:
        output_height = rows * char_height
    
    output_width = output_width + (output_width % 2)
    output_height = output_height + (output_height % 2)

    text_rgb = hex_to_rgb(text_color)
    bg_rgb = hex_to_rgb(bg_color)

    params = {
        "cols": cols,
        "rows": rows,
        "font_size": font_size,
        "output_width": output_width,
        "output_height": output_height,
        "threshold": threshold,
        "contrast_exponent": contrast_exponent,
        "text_rgb": text_rgb,
        "bg_rgb": bg_rgb,
    }

    cell_width = char_width
    cell_height = char_height

    num_workers = workers if workers else max(1, cpu_count() - 1)
    
    print(f"ASCII grid: {cols}x{rows} characters")
    print(f"Character size: {char_width}x{char_height}")
    print(f"Output: {output_width}x{output_height}")
    print(f"Using {num_workers} parallel workers")

    # Read all frames into memory first (cv2.VideoCapture isn't process-safe)
    print("Reading video frames...")
    frames = []
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        frames.append(frame)
    cap.release()
    print(f"Loaded {len(frames)} frames into memory")

    print("Starting ffmpeg encoder...")
    ffmpeg_cmd = [
        "ffmpeg",
        "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{output_width}x{output_height}",
        "-r", str(fps),
        "-i", "-",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-crf", "18",
        "-preset", "fast",
        output_path,
    ]

    ffmpeg_process = subprocess.Popen(
        ffmpeg_cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    try:
        print("Processing frames in parallel...")
        with Pool(
            processes=num_workers,
            initializer=worker_init,
            initargs=(font_size, cell_width, cell_height, params),
        ) as pool:
            chunksize = max(1, len(frames) // (num_workers * 4))
            
            for frame_num, frame_bytes in enumerate(
                pool.imap(process_frame, frames, chunksize=chunksize)
            ):
                ffmpeg_process.stdin.write(frame_bytes)
                
                if (frame_num + 1) % 30 == 0:
                    progress = 100 * (frame_num + 1) / len(frames)
                    print(f"Processed {frame_num + 1}/{len(frames)} frames ({progress:.1f}%)")

        ffmpeg_process.stdin.close()
        ffmpeg_process.wait()
        
        if ffmpeg_process.returncode != 0:
            stderr = ffmpeg_process.stderr.read().decode()
            raise RuntimeError(f"ffmpeg failed: {stderr}")
        
        print(f"Processed {len(frames)} frames total")
        print(f"Output saved to: {output_path}")

    except BrokenPipeError:
        stderr = ffmpeg_process.stderr.read().decode()
        print(f"ffmpeg error: {stderr}", file=sys.stderr)
        raise
    finally:
        if ffmpeg_process.poll() is None:
            ffmpeg_process.kill()


def detect_media_type(filepath: str) -> str:
    """Detect if file is an image or video based on extension."""
    ext = Path(filepath).suffix.lower()
    if ext in IMAGE_EXTENSIONS:
        return "image"
    if ext in VIDEO_EXTENSIONS:
        return "video"
    raise ValueError(f"Unknown file type: {ext}. Supported: {IMAGE_EXTENSIONS | VIDEO_EXTENSIONS}")


def generate_output_path(input_path: str) -> str:
    """Generate output path by adding _ascii before the extension."""
    p = Path(input_path)
    return str(p.with_stem(p.stem + "_ascii"))


def main():
    parser = argparse.ArgumentParser(
        description="Convert images and videos to ASCII art"
    )
    parser.add_argument("input", help="Input file path")
    parser.add_argument("output", nargs="?", help="Output file path (auto-generated if not set)")
    parser.add_argument("--cols", type=int, default=150, help="Number of ASCII columns")
    parser.add_argument("--font-size", type=int, default=12, help="Font size in pixels")
    parser.add_argument("--text-color", default="#404040", help="Text color (hex)")
    parser.add_argument("--bg-color", default="#0a0a0a", help="Background color (hex)")
    parser.add_argument("--threshold", type=float, default=0.15, help="Brightness threshold")
    parser.add_argument("--contrast", type=float, default=2.0, help="Contrast exponent")
    parser.add_argument("--width", type=int, help="Output width (auto if not set)")
    parser.add_argument("--height", type=int, help="Output height (auto if not set)")
    parser.add_argument("--transparent", action="store_true", help="Transparent background (images only)")
    parser.add_argument("--invert", action="store_true", help="Invert brightness (images only)")
    parser.add_argument("--workers", type=int, help="Number of parallel workers (videos only)")

    args = parser.parse_args()
    
    media_type = detect_media_type(args.input)
    
    if args.output is None:
        args.output = generate_output_path(args.input)

    if media_type == "image":
        convert_image(
            args.input,
            args.output,
            cols=args.cols,
            font_size=args.font_size,
            text_color=args.text_color,
            bg_color=args.bg_color,
            threshold=args.threshold,
            contrast_exponent=args.contrast,
            output_width=args.width,
            output_height=args.height,
            transparent=args.transparent,
            invert=args.invert,
        )
    else:
        convert_video(
            args.input,
            args.output,
            cols=args.cols,
            font_size=args.font_size,
            text_color=args.text_color,
            bg_color=args.bg_color,
            threshold=args.threshold,
            contrast_exponent=args.contrast,
            output_width=args.width,
            output_height=args.height,
            workers=args.workers,
        )


if __name__ == "__main__":
    main()
