"""UrbanSense-AI — load a standardized RGB patch from the READ-ONLY zip by its internal path.
Never extracts the whole archive; reads a single member into memory. The archive is opened
read-only and never modified."""
import io, zipfile, functools
import config

@functools.lru_cache(maxsize=1)
def _zip():
    if not (config.RGB_ARCHIVE and config.RGB_ARCHIVE):
        raise FileNotFoundError("RGB archive not located; set URBANSENSE_RGB_ARCHIVE")
    return zipfile.ZipFile(config.RGB_ARCHIVE, "r")

@functools.lru_cache(maxsize=1)
def _names():
    return set(_zip().namelist())

def image_exists(internal_path: str) -> bool:
    try:
        return internal_path in _names()
    except Exception:
        return False

def load_png_bytes(internal_path: str) -> bytes:
    """Return the raw PNG bytes for an internal archive path, or raise KeyError if absent."""
    if internal_path not in _names():
        raise KeyError(f"{internal_path} not in {config.RGB_ARCHIVE}")
    with _zip().open(internal_path) as f:
        return f.read()

def load_pil(internal_path: str):
    from PIL import Image
    return Image.open(io.BytesIO(load_png_bytes(internal_path))).convert("RGB")
