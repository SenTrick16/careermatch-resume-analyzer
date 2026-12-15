import pytest
from docx import Document

from resume_parser import ResumeParser


def test_parse_txt_utf8_and_latin1(tmp_path):
    parser = ResumeParser()

    utf8_file = tmp_path / "resume.txt"
    utf8_file.write_text("Jane Doe\n\nPython   Developer", encoding="utf-8")
    assert parser.clean_text(parser.parse_resume(str(utf8_file), "txt")) == "Jane Doe Python Developer"

    latin1_file = tmp_path / "resume_latin1.txt"
    latin1_file.write_bytes("José García - Backend Engineer".encode("latin-1"))
    assert "Backend Engineer" in parser.parse_resume(str(latin1_file), "txt")


def test_parse_txt_rejects_empty_and_binary(tmp_path):
    parser = ResumeParser()

    empty_file = tmp_path / "empty.txt"
    empty_file.write_text("   \n  ", encoding="utf-8")
    with pytest.raises(ValueError, match="empty"):
        parser.parse_resume(str(empty_file), "txt")

    binary_file = tmp_path / "bin.txt"
    binary_file.write_bytes(b"hello\x00world")
    with pytest.raises(ValueError, match="binary"):
        parser.parse_resume(str(binary_file), "txt")


def test_parse_docx_extracts_paragraphs_and_tables(tmp_path):
    parser = ResumeParser()
    docx_path = tmp_path / "resume.docx"

    doc = Document()
    doc.add_paragraph("Alex Rivera")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Skills"
    table.cell(0, 1).text = "Python, FastAPI, Docker"
    doc.save(docx_path)

    extracted = parser.parse_resume(str(docx_path), "docx")
    assert "Alex Rivera" in extracted
    assert "Python, FastAPI, Docker" in extracted


def test_parse_docx_rejects_corrupt_and_empty(tmp_path):
    parser = ResumeParser()

    bad_docx = tmp_path / "corrupt.docx"
    bad_docx.write_bytes(b"not a zip archive")
    with pytest.raises(ValueError, match="Invalid or corrupt DOCX"):
        parser.parse_resume(str(bad_docx), "docx")

    empty_docx = tmp_path / "empty.docx"
    Document().save(empty_docx)
    with pytest.raises(ValueError, match="No text content"):
        parser.parse_resume(str(empty_docx), "docx")


def test_parse_pdf_rejects_corrupt_header(tmp_path):
    parser = ResumeParser()
    bad_pdf = tmp_path / "bad.pdf"
    bad_pdf.write_bytes(b"NOT_A_PDF")
    with pytest.raises(ValueError, match="Invalid or corrupt PDF"):
        parser.parse_resume(str(bad_pdf), "pdf")


def test_unsupported_extension(tmp_path):
    parser = ResumeParser()
    f = tmp_path / "resume.doc"
    f.write_bytes(b"old doc")
    with pytest.raises(ValueError, match="Unsupported file type"):
        parser.parse_resume(str(f), "doc")
