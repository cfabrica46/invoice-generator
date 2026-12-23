"""Create an empty invoice template from a reference invoice PDF.

Usage: python scripts/build_template.py SOURCE.pdf [DESTINATION.pdf]

The source is only read. Form values are cleared and non-form annotations
(such as manually added bonus rows) are removed.
"""
import sys
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from invoice_generator.pdf import REQUIRED_FIELDS  # noqa: E402


def main() -> int:
    if len(sys.argv) not in (2, 3):
        print(__doc__)
        return 2
    source = Path(sys.argv[1])
    destination = Path(sys.argv[2] if len(sys.argv) == 3 else "templates/invoice_template.pdf")
    if destination.exists():
        print(f"Error: {destination} already exists; remove it first.", file=sys.stderr)
        return 2
    doc = pymupdf.open(source)
    page = doc[0]
    widgets = list(page.widgets())
    missing = set(REQUIRED_FIELDS) - {w.field_name for w in widgets}
    if missing:
        print(f"Error: source has no form fields: {sorted(missing)}", file=sys.stderr)
        return 2
    for widget in widgets:
        widget.field_value = ""
        widget.update()
    for annot in list(page.annots()):
        page.delete_annot(annot)
    destination.parent.mkdir(parents=True, exist_ok=True)
    doc.save(destination)
    print(f"Template written to {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
