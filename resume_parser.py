import os
import re
import zipfile

import PyPDF2
from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from PyPDF2.errors import PdfReadError


class ResumeParser:
    """Extracts and cleans text from PDF, DOCX, and TXT resume files."""

    def parse_pdf(self, file_path: str) -> str:
        """Extract text from a valid, unencrypted PDF."""
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"PDF file not found: {file_path}")

        with open(file_path, "rb") as f:
            header = f.read(5)
            if header != b"%PDF-":
                raise ValueError("Invalid or corrupt PDF file")
            f.seek(0)
            try:
                reader = PyPDF2.PdfReader(f)
                if reader.is_encrypted:
                    try:
                        if reader.decrypt("") == 0:
                            raise ValueError(
                                "Encrypted PDFs are not supported. Please upload an unencrypted PDF."
                            )
                    except ValueError:
                        raise
                    except Exception as exc:
                        raise ValueError(
                            "Encrypted PDFs are not supported. Please upload an unencrypted PDF."
                        ) from exc

                if len(reader.pages) == 0:
                    raise ValueError("PDF file is empty")

                chunks = []
                for page in reader.pages:
                    page_text = page.extract_text()
                    if page_text:
                        chunks.append(page_text)
            except ValueError:
                raise
            except PdfReadError as exc:
                raise ValueError(f"Corrupt or unreadable PDF file: {exc}") from exc

        text = "\n".join(chunks)
        if not text.strip():
            raise ValueError("No text content found in PDF (scanned image PDFs are not supported)")
        return text

    def parse_docx(self, file_path: str) -> str:
        """Extract text from DOCX paragraphs and tables."""
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"DOCX file not found: {file_path}")

        if not zipfile.is_zipfile(file_path):
            raise ValueError("Invalid or corrupt DOCX file")

        try:
            doc = Document(file_path)
        except (PackageNotFoundError, zipfile.BadZipFile) as exc:
            raise ValueError(f"Corrupt or unreadable DOCX file: {exc}") from exc

        chunks = [para.text.strip() for para in doc.paragraphs if para.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                row_text = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if row_text:
                    chunks.append(" ".join(row_text))

        text = "\n".join(chunks)
        if not text.strip():
            raise ValueError("No text content found in DOCX")
        return text

    def parse_txt(self, file_path: str) -> str:
        """Read a plain-text TXT resume file."""
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"TXT file not found: {file_path}")

        with open(file_path, "rb") as raw_file:
            raw_bytes = raw_file.read()

        if b"\x00" in raw_bytes:
            raise ValueError("Invalid TXT file (binary content detected)")

        text = None
        for encoding in ("utf-8", "latin-1"):
            try:
                text = raw_bytes.decode(encoding)
                break
            except UnicodeDecodeError:
                continue

        if text is None:
            raise ValueError("Unable to decode TXT file")
        if not text.strip():
            raise ValueError("TXT file is empty")
        return text

    def parse_resume(self, file_path: str, file_type: str) -> str:
        """Dispatch parsing by validated file extension."""
        normalized = file_type.lower().strip()
        parsers = {
            "pdf": self.parse_pdf,
            "docx": self.parse_docx,
            "txt": self.parse_txt,
        }
        handler = parsers.get(normalized)
        if handler is None:
            raise ValueError(f"Unsupported file type: {file_type}. Supported: pdf, docx, txt")
        return handler(file_path)

    def clean_text(self, text: str) -> str:
        """Normalize whitespace in extracted resume text."""
        return re.sub(r"\s+", " ", text).strip()
