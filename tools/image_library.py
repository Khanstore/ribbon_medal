"""Helpers shared by the Odoo importer and offline catalog checks."""

from base64 import b64decode
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / 'static' / 'src' / 'images'
SLOTS = {
    'ribbon_product_tmpl_id': ('ribbons', 'ribbon'),
    'medal_product_tmpl_id': ('medals', 'medal'),
    'device_product_tmpl_id': ('attachments', 'attachment'),
}


def source_path(field, xmlid):
    folder, fallback = SLOTS[field]
    prefix = 'attachment_' if folder == 'attachments' else 'ribbon_medal_decoration_'
    if xmlid.startswith(prefix):
        return folder + '/' + xmlid[len(prefix) :] + '.png'
    return 'defaults/' + fallback + '.png'


def _read_source(relative):
    path = (ROOT / relative).resolve()
    if ROOT not in path.parents or path.suffix != '.png':
        raise ValueError('Invalid image path')
    if path.stat().st_size > 10 * 1024 * 1024:
        raise ValueError('PNG exceeds 10 MB')
    return path.read_bytes()


def _validate_png(raw):
    with Image.open(BytesIO(raw)) as img:
        if img.format != 'PNG' or max(img.size) > 4096 or getattr(img, 'is_animated', False):
            raise ValueError('Use a single PNG up to 4096 pixels per side')
        img.load()
    return raw


def read_png(relative):
    return _validate_png(_read_source(relative))


def prepare_artwork(relative, current, stamp):
    """Skip pixel decoding only for a previously loaded, unchanged source and product."""
    raw = _read_source(relative)
    source = digest(raw)
    status = decision(current, stamp, source)
    if status != 'unchanged':
        _validate_png(raw)
    return status, source, raw


def digest(data):
    return sha256(data).hexdigest()


def decision(current, stamp, source_hash):
    if not current:
        return 'load'
    previous, _, stored = (stamp or '').partition(':')
    if not stored or digest(b64decode(current)) != stored:
        return 'protected'
    return 'unchanged' if previous == source_hash else 'load'
