"""Apply a date string to an image, the same way ``thumbnails-generate`` does.

Standalone one-shot utility: takes any image file and draws a date string on it using the
exact same text rendering as :func:`ai_vt_singer.thumbnails.apply_text` (bottom-centre,
stroked font, resized to at most 500x500), then saves the result as a JPEG.

Usage::

    date-image <image> <date-string> [--font <file>] [--out-dir <dir>] [--project <name>]

* ``<image>``       — input image (any format Pillow can open).
* ``<date-string>`` — the text to draw (e.g. ``"2026-12-01"`` or unquoted ``December 2026``;
  multiple words are joined with spaces, so quoting is optional).
* ``--font <file>`` — font file to use; defaults to the project's configured font
  (``[project] font-file``, inside ``fonts/``). A bare filename is also looked up in the
  project's ``fonts/`` directory.
* ``--out-dir <dir>`` — where to write the JPEG (created if missing); defaults to the
  current directory. The output name is ``<image-stem> <date-string>.jpg``.
"""

from __future__ import annotations

import sys
from pathlib import Path

from loguru import logger
from PIL import Image, UnidentifiedImageError

from .cli import chdir_to_project
from .thumbnails import apply_text

USAGE = "Usage: date-image <image> <date-string...> [--font <file>] [--out-dir <dir>] [--project <name>]"


def _parse_args(remaining: list[str]) -> tuple[list[str], dict[str, str]]:
    """Split positional arguments out of the ``--font`` / ``--out-dir`` options.

    Accepts both ``--opt value`` and ``--opt=value`` forms, in any position (mirroring how
    :func:`ai_vt_singer.cli.chdir_to_project` handles ``--project``).

    Args:
        remaining: The arguments left after ``chdir_to_project()``.

    Returns:
        A tuple ``(positionals, options)`` where ``options`` maps option name (without the
        leading dashes) to its value.

    Raises:
        SystemExit: If an option is given without a value.
    """
    positionals: list[str] = []
    options: dict[str, str] = {}
    i = 0
    while i < len(remaining):
        arg = remaining[i]
        if arg in ("--font", "--out-dir"):
            if i + 1 >= len(remaining):
                raise SystemExit(f"error: {arg} requires a value")
            options[arg[2:]] = remaining[i + 1]
            i += 2
        elif arg.startswith(("--font=", "--out-dir=")):
            key, _, val = arg.partition("=")
            options[key[2:]] = val
            i += 1
        else:
            positionals.append(arg)
            i += 1
    return positionals, options


def _resolve_font(font_arg: str | None, orig_cwd: Path) -> str | Path | None:
    """Resolve the ``--font`` argument to an existing font file.

    Tries, in order: the path as given (relative paths against the project directory), the
    same path relative to the directory the command was invoked from, and a bare filename
    inside the active project's ``fonts/`` directory.

    Args:
        font_arg: The user-supplied font path/filename (or ``None`` for the project default).
        orig_cwd: The working directory at invocation time (before any project chdir).

    Returns:
        A usable font path, or ``None`` when no explicit font was given (in which case
        :func:`ai_vt_singer.thumbnails.apply_text` falls back to the project's configured
        font). If an explicit font is given but cannot be found anywhere, it is returned as-is
        so that ``apply_text`` reports a clear "font not found" error.
    """
    if font_arg is None:
        return None

    candidate = Path(font_arg).expanduser()
    candidates = [candidate]
    if not candidate.is_absolute():
        candidates.append(orig_cwd / candidate)
    from . import get_project

    candidates.append(get_project().fonts_dir / font_arg)

    for c in candidates:
        if c.is_file():
            return c
    return candidate


def date_image() -> None:
    """Apply a date string to an image and save the result as a JPEG.

    Raises:
        SystemExit: If arguments are missing, the input image cannot be opened, or the font
            (when given explicitly) is not found.
    """
    # Relative file arguments are resolved against the directory the command was invoked
    # from, not the project directory (chdir_to_project may change it below).
    orig_cwd = Path.cwd()

    if any(a in ("-h", "--help") for a in sys.argv[1:]):
        print(USAGE)
        return

    remaining = chdir_to_project()

    positionals, options = _parse_args(remaining)
    if len(positionals) < 2:
        logger.error(USAGE)
        sys.exit(1)

    image_arg = Path(positionals[0]).expanduser()
    image_path = image_arg if image_arg.is_absolute() else orig_cwd / image_arg
    date_string = " ".join(positionals[1:])

    if not image_path.is_file():
        logger.error(f"[DATE-IMG] Image not found: {image_path}")
        sys.exit(1)

    out_arg = Path(options.get("out-dir", ".")).expanduser()
    out_dir = (out_arg if out_arg.is_absolute() else orig_cwd / out_arg).resolve()
    font_file = _resolve_font(options.get("font"), orig_cwd)

    try:
        image = Image.open(image_path)
    except (UnidentifiedImageError, OSError) as e:
        logger.error(f"[DATE-IMG] Could not open '{image_path}': {e}")
        sys.exit(1)

    result = apply_text(image, date_string, font_file=font_file)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{image_path.stem} {date_string}.jpg"
    result.convert("RGB").save(out_path, "JPEG")
    logger.success(f"[DATE-IMG] Wrote {out_path}")


if __name__ == "__main__":
    date_image()
