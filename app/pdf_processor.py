import fitz


def extract_highlights_from_pdf(file_bytes: bytes):
    doc = fitz.open(stream=file_bytes, filetype='pdf')
    highlights = []
    for page_num in range(len(doc)):
        page = doc.load_page(page_num)
        annots = page.annots()
        if not annots:
            continue
        for annot in annots:
            if annot.type[0] == 8:  # highlight
                vertices = annot.vertices
                text_parts = []
                for i in range(0, len(vertices), 4):
                    rect = fitz.Quad(vertices[i:i+4]).rect
                    text = page.get_text('text', clip=rect).strip()
                    if text:
                        text_parts.append(text)
                full_text = ' '.join(text_parts).strip()
                if full_text:
                    highlights.append({
                        'page': page_num + 1,
                        'text': full_text,
                        'annotation_ref': str(annot.info.get('id', annot.xref)),
                        'note': ''
                    })
    doc.close()
    return highlights
