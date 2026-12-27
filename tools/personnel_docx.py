"""Read editable Word personnel tables without running Word or external links."""

from io import BytesIO
from zipfile import BadZipFile, ZipFile

from lxml import etree

_WORD_NAMESPACES = (
    'http://schemas.openxmlformats.org/wordprocessingml/2006/main',
    'http://purl.oclc.org/ooxml/wordprocessingml/main',
)


class PersonnelWordError(ValueError):
    pass


def read_personnel_docx(raw, heading_key, is_personnel_header, max_rows=2000, max_columns=64):
    """Return a common heading and rows, keeping identifiers as Unicode text."""
    try:
        with ZipFile(BytesIO(raw)) as archive:
            entries = archive.infolist()
            if len(entries) > 4096 or sum(item.file_size for item in entries) > 48 * 1024 * 1024:
                raise PersonnelWordError('Use a smaller Word document for this import.')
            if sum(item.filename == 'word/document.xml' for item in entries) != 1:
                raise PersonnelWordError('Save the file as a Word Document (.docx) and upload it again.')
            xml = archive.read('word/document.xml')
        parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
        root = etree.fromstring(xml, parser=parser)
    except (BadZipFile, KeyError, etree.XMLSyntaxError) as error:
        raise PersonnelWordError(
            'The Word document could not be read. Save it as .docx and try again.'
        ) from error
    if root.getroottree().docinfo.doctype:
        raise PersonnelWordError(
            'Save the document as a standard .docx file without a document type declaration.'
        )
    namespace = etree.QName(root).namespace
    if namespace not in _WORD_NAMESPACES:
        raise PersonnelWordError('Use a Word Document (.docx) containing a personnel table.')
    ns = {'w': namespace}

    def tag(name):
        return '{%s}%s' % (namespace, name)

    body = root.find('w:body', ns)
    if body is None:
        raise PersonnelWordError('The Word document has no readable body.')
    result = []
    headings = None
    for table in body.findall('.//w:tbl', ns):
        if any(parent.tag == tag('tbl') for parent in table.iterancestors()):
            continue
        table_started = False
        for row in table.findall('w:tr', ns):
            cells = row.findall('w:tc', ns)
            values = []
            for cell in cells:
                paragraphs = []
                for paragraph in cell.findall('w:p', ns):
                    paragraphs.append(
                        ''.join(
                            node.text or '' if node.tag == tag('t') else ' '
                            for node in paragraph.iter()
                            if node.tag in (tag('t'), tag('tab'), tag('br'), tag('cr'))
                        )
                    )
                values.append(' '.join(' '.join(paragraphs).split()))
            if not any(values):
                continue
            keys = [heading_key(value) for value in values]
            if headings is not None and keys == headings:
                table_started = True
                continue
            if not table_started:
                if not is_personnel_header(values):
                    continue
                if headings is not None:
                    raise PersonnelWordError('Use the same column headings in every personnel table.')
                headings = keys
                result.append(values)
                table_started = True
                continue
            if len(cells) != len(headings) or len(cells) > max_columns:
                raise PersonnelWordError('Each personnel row must have the same columns as the heading row.')
            for cell in cells:
                span = cell.find('w:tcPr/w:gridSpan', ns)
                if (
                    cell.find('w:tcPr/w:vMerge', ns) is not None
                    or cell.find('w:tcPr/w:hMerge', ns) is not None
                    or (span is not None and span.get(tag('val')) != '1')
                    or cell.find('.//w:tbl', ns) is not None
                ):
                    raise PersonnelWordError(
                        'Unmerge personnel cells and use one complete table row per person.'
                    )
            result.append(values)
            if len(result) > max_rows + 1:
                raise PersonnelWordError('Import at most %s personnel rows per bulk order.' % max_rows)
    if len(result) < 2:
        raise PersonnelWordError(
            'Include an editable Word table with Name and BP / ID Number or Mobile headings. '
            'For a list stored as an image, export it as PDF or upload the image to use OCR.'
        )
    return result
