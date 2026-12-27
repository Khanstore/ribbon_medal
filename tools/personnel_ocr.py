import csv
import os
import shutil
import subprocess
from bisect import bisect_right
from collections import Counter, defaultdict
from io import BytesIO, StringIO
from pathlib import Path
from statistics import median_low

from PIL import Image, ImageOps, ImageStat

PHOTO_SUFFIXES = {'.jpg', '.jpeg', '.png'}
OCR_LANGUAGES = [('ben+eng', 'Bangla and English'), ('eng', 'English')]
_MAX_PIXELS = 20_000_000
_MAX_ROWS = 101  # Includes the heading row.
_MAX_COLUMNS = 24
_INK = [255 if level < 150 else 0 for level in range(256)]
_RESAMPLE = getattr(Image, 'Resampling', Image)


class PersonnelOCRError(ValueError):
    pass


def _profile(image, horizontal):
    size = (1, image.height) if horizontal else (image.width, 1)
    return image.resize(size, _RESAMPLE.BOX).tobytes()


def _rule_centres(profile, minimum):
    runs = []
    for position, value in enumerate(profile):
        if value >= minimum:
            if not runs or position - runs[-1][-1] > 3:
                runs.append([])
            runs[-1].append(position)
    return [median_low(run) for run in runs]


def _grid_is_valid(columns, rows):
    return (
        3 <= len(columns) <= _MAX_COLUMNS + 1
        and 3 <= len(rows) <= _MAX_ROWS + 1
        and all(right - left >= 10 for left, right in zip(columns, columns[1:]))
        and all(bottom - top >= 10 for top, bottom in zip(rows, rows[1:]))
    )


def _photo_grid(gray):
    preview = gray.copy()
    preview.thumbnail((1000, 1500))
    preview = preview.point(_INK)

    def horizontal_score(angle):
        rotated = preview.rotate(angle, expand=True, fillcolor=0)
        return sum(max(0, ink - 78) ** 2 for ink in _profile(rotated, horizontal=True))

    angle = max((0, *(step / 4 for step in range(-16, 17) if step)), key=horizontal_score)
    gray = gray.rotate(angle, _RESAMPLE.BICUBIC, expand=True, fillcolor=255)
    ink = gray.point(_INK)
    rows = _rule_centres(_profile(ink, horizontal=True), 78)
    if 3 <= len(rows) <= _MAX_ROWS + 1:
        bands = []
        for top, bottom in zip(rows, rows[1:]):
            band = ink.crop((0, top, ink.width, bottom))
            bands.append(_rule_centres(_profile(band, horizontal=False), 145))
        counts = Counter(len(band) for band in bands if 3 <= len(band) <= _MAX_COLUMNS + 1)
        if counts:
            count, votes = counts.most_common(1)[0]
            anchors = [median_low(col) for col in zip(*(band for band in bands if len(band) == count))]
            if votes * 2 >= len(bands) and _grid_is_valid(anchors, rows):
                tolerance = min(right - left for left, right in zip(anchors, anchors[1:])) // 3
                columns, warnings = [], []
                for band in bands:
                    points, weak = [], set()
                    for index, anchor in enumerate(anchors):
                        nearest = min(band, key=lambda position: abs(position - anchor), default=-ink.width)
                        if abs(nearest - anchor) > tolerance:
                            nearest = anchor
                            weak.update(i for i in (index - 1, index) if 0 <= i < count - 1)
                        points.append(nearest)
                    columns.append(points)
                    warnings.append(weak)
                return gray, rows, columns, warnings
    raise PersonnelOCRError(
        'OCR could not locate a ruled table. Use an upright image showing all row and column lines.'
    )


def _pdf_grid(page, size):
    """Use full-length vector rules when a PDF has visible glyphs but no text layer."""
    verticals = defaultdict(set)
    horizontals = []
    for edge in page.edges:
        if edge['orientation'] == 'v' and edge['height'] >= 15:
            verticals[round(edge['top']), round(edge['bottom'])].add(round(edge['x0'], 1))
        elif edge['orientation'] == 'h' and edge['width'] >= page.width * 0.3:
            horizontals.append(edge)
    ordered = sorted(
        verticals.items(), key=lambda item: (item[0][1] - item[0][0]) * len(item[1]), reverse=True
    )
    width, height = size
    for (top, bottom), positions in ordered:
        if not 3 <= len(positions) <= _MAX_COLUMNS + 1:
            continue
        left, *_, right = sorted(positions)
        matching = sorted(
            {
                round(edge['top'], 1)
                for edge in horizontals
                if abs(edge['x0'] - left) <= 2 and abs(edge['x1'] - right) <= 2
            }
        )
        rows = [position for position in matching if top - 2 <= position <= bottom + 2]
        previous = [position for position in matching if position < top - 2]
        if previous and len(rows) >= 3 and rows[0] - previous[-1] <= 1.8 * (rows[1] - rows[0]):
            rows.insert(0, previous[-1])
        pixels_x = sorted({round((pos - page.bbox[0]) * width / page.width) for pos in positions})
        pixels_y = sorted({round((pos - page.bbox[1]) * height / page.height) for pos in rows})
        if _grid_is_valid(pixels_x, pixels_y):
            count = len(pixels_y) - 1
            return pixels_y, [pixels_x] * count, [set() for _ in range(count)]
    return None


def _scan_canvas(gray, rows, columns):
    gap = 18
    widths = [
        max(right - left for left, right in cells)
        for cells in zip(*(zip(points, points[1:]) for points in columns))
    ]
    x_starts, y_starts = [0], [0]
    for width in widths:
        x_starts.append(x_starts[-1] + width + gap)
    for top, bottom in zip(rows, rows[1:]):
        y_starts.append(y_starts[-1] + bottom - top + gap)
    canvas = Image.new('L', (x_starts[-1], y_starts[-1]), 255)
    for row, (top, bottom) in enumerate(zip(rows, rows[1:])):
        for col, (left, right) in enumerate(zip(columns[row], columns[row][1:])):
            cell = gray.crop((left + 3, top + 3, right - 3, bottom - 3))
            if ImageStat.Stat(cell).median[0] < 127:
                cell = ImageOps.invert(cell)
            canvas.paste(cell, (x_starts[col] + gap // 2, y_starts[row] + gap // 2))
    scale = 2 if max(canvas.size) < 2100 else 1
    if scale == 2:
        canvas = canvas.resize((canvas.width * 2, canvas.height * 2), _RESAMPLE.LANCZOS)
    return canvas, [point * scale for point in x_starts], [point * scale for point in y_starts]


def _tesseract_tsv(image, language, executable, timeout):
    if language not in dict(OCR_LANGUAGES):
        raise PersonnelOCRError('Select an OCR language from the upload wizard.')
    binary = shutil.which(executable or 'tesseract')
    if not binary and not executable and os.name == 'nt':
        default = Path(os.environ.get('ProgramFiles', 'C:/Program Files')) / 'Tesseract-OCR' / 'tesseract.exe'
        binary = str(default) if default.is_file() else None
    if not binary:
        raise PersonnelOCRError('Install Tesseract on the Odoo server or set ribbon_medal.tesseract_path.')
    data = BytesIO()
    image.save(data, 'PNG', dpi=(300, 300))
    try:
        result = subprocess.run(
            [binary, 'stdin', 'stdout', '-l', language, '--psm', '11', '-c', 'tessedit_create_tsv=1'],
            input=data.getvalue(),
            capture_output=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as error:
        raise PersonnelOCRError('OCR timed out. Try a smaller or sharper copy of the table.') from error
    except OSError as error:
        raise PersonnelOCRError(
            'Odoo could not start Tesseract. Check its executable path and permissions.'
        ) from error
    if b'Error opening data file' in result.stderr or b'Failed loading language' in result.stderr:
        raise PersonnelOCRError('Install the selected Tesseract language packs on the Odoo server.')
    if result.returncode:
        raise PersonnelOCRError('Tesseract could not read the table image.')
    return result.stdout.decode('utf-8')


def _read_cells(tsv, x, y, warnings):
    cells = [[[] for _ in x[1:]] for _ in y[1:]]
    reader = csv.DictReader(StringIO(tsv), delimiter='\t', quoting=csv.QUOTE_NONE)
    if not {'text', 'conf', 'left', 'top', 'width', 'height'} <= set(reader.fieldnames or []):
        raise PersonnelOCRError('Tesseract did not return positioned OCR text. Check the OCR installation.')
    for word in reader:
        text = (word['text'] or '').strip()
        if not text or float(word['conf']) < 0:
            continue
        left, top, width, height = (int(word[key]) for key in ('left', 'top', 'width', 'height'))
        col = bisect_right(x, left + width / 2) - 1
        row = bisect_right(y, top + height / 2) - 1
        if 0 <= row < len(cells) and 0 <= col < len(x) - 1:
            cells[row][col].append(text)
            if float(word['conf']) < 70 or left < x[col] or left + width > x[col + 1]:
                warnings[row].add(col)
    table = [[' '.join(cell) for cell in row] for row in cells]
    if not any(any(row) for row in table[1:]):
        raise PersonnelOCRError('OCR found no readable personnel rows. Check the language and image quality.')
    return table, [sorted(weak) for weak in warnings]


def _scan_table(image, language, executable, timeout, grid=None):
    gray = ImageOps.autocontrast(image.convert('L'))
    if grid:
        rows, columns, warnings = grid
    else:
        gray, rows, columns, warnings = _photo_grid(gray)
    canvas, x, y = _scan_canvas(gray, rows, columns)
    return _read_cells(_tesseract_tsv(canvas, language, executable, timeout), x, y, warnings)


def read_personnel_photo(raw, language, executable=None, timeout=60):
    try:
        with Image.open(BytesIO(raw), formats=['JPEG', 'PNG']) as image:
            if image.width * image.height > _MAX_PIXELS or getattr(image, 'n_frames', 1) != 1:
                raise PersonnelOCRError('Use a single JPEG or PNG image under 20 megapixels.')
            image = ImageOps.exif_transpose(image).convert('RGBA')
            image.thumbnail((1800, 2600))
            background = Image.new('RGBA', image.size, 'white')
            background.alpha_composite(image)
    except (OSError, Image.DecompressionBombError) as error:
        raise PersonnelOCRError('The upload could not be opened as a JPEG or PNG image.') from error
    return _scan_table(background, language, executable, timeout)


def read_personnel_pdf_page(page, language, executable=None, timeout=60):
    resolution = min(210, 72 * min(2050 / page.width, 2600 / page.height))
    try:
        image = page.to_image(resolution=resolution, antialias=True).original
    except (ImportError, OSError, TypeError, RuntimeError, ValueError) as error:
        raise PersonnelOCRError(
            'PDF OCR needs a pdfplumber installation with PDFium rendering support.'
        ) from error
    return _scan_table(image, language, executable, timeout, _pdf_grid(page, image.size))
