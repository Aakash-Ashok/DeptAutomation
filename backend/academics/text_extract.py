"""Extract plain text from uploaded documents and split it into retrieval chunks."""
import os
import re


def extract_text(file_field):
    """Return the text of a PDF, DOCX or TXT file (empty string if it can't be read)."""
    name = file_field.name.lower()
    ext = os.path.splitext(name)[1]
    try:
        file_field.open("rb")
        if ext == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(file_field)
            text = "\n".join((page.extract_text() or "") for page in reader.pages)
        elif ext == ".docx":
            import docx

            document = docx.Document(file_field)
            text = "\n".join(p.text for p in document.paragraphs)
        elif ext == ".txt":
            text = file_field.read().decode("utf-8", errors="replace")
        else:
            text = ""
    except Exception:  # corrupt or unsupported file: keep the upload, just no text
        text = ""
    finally:
        try:
            file_field.close()
        except Exception:
            pass
    return re.sub(r"[ \t]+", " ", text).strip()


def chunk_text(text, size=900, overlap=150):
    """Split text into overlapping chunks of roughly `size` characters, on paragraph/sentence boundaries."""
    text = text.strip()
    if not text:
        return []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n|\n", text) if p.strip()]
    chunks, current = [], ""
    for para in paragraphs:
        while len(para) > size:  # very long paragraph: split by sentences/characters
            cut = para.rfind(". ", 0, size)
            cut = cut + 1 if cut > size // 2 else size
            pieces = para[:cut]
            para = para[cut:].strip()
            if current:
                chunks.append(current)
                current = ""
            chunks.append(pieces.strip())
        if len(current) + len(para) + 1 > size and current:
            chunks.append(current)
            current = current[-overlap:] + " " + para if overlap else para
        else:
            current = f"{current}\n{para}" if current else para
    if current:
        chunks.append(current)
    return chunks


def index_note(note):
    """(Re)build a note's extracted text and retrieval chunks."""
    from .models import NoteChunk

    note.extracted_text = extract_text(note.file)
    note.save(update_fields=["extracted_text"])
    note.chunks.all().delete()
    NoteChunk.objects.bulk_create(NoteChunk(note=note, index=i, text=c) for i, c in enumerate(chunk_text(note.extracted_text)))
