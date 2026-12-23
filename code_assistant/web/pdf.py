"""Extraction du texte d'un PDF, lancée dans un processus séparé : un fichier piégé ne bloque pas le serveur.

Usage : python pdf.py < document.pdf > texte.txt
"""
import io
import sys

MAX_PAGES = 40
MAX_CHARS = 60_000


def main() -> int:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(sys.stdin.buffer.read()))
    if reader.is_encrypted and not reader.decrypt(""):
        return 3
    texte = ""
    for page in reader.pages[:MAX_PAGES]:
        texte += (page.extract_text() or "") + "\n"
        if len(texte) > MAX_CHARS:
            break
    sys.stdout.buffer.write(texte[:MAX_CHARS].encode("utf-8", "replace"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
