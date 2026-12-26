# Tasks

## TASK-001: PDF analysis and feasibility: done
Findings: the reference PDFs are AcroForm files (Canva-generated October is
flat). PyMuPDF can fill all 7 fields, draw items, and flatten. Proof of concept
approved. Numbering confirmed as +1 per calendar month.

## TASK-002: Business logic, configuration, and tests: done
`invoice_generator/` (billing periods, rates with effective periods, numbering,
money, config, invoice, output naming, CLI summary) with unit tests in `tests/`.

## TASK-003: PDF layer: done
`invoice_generator/pdf.py` fills the template from an `Invoice`, draws up to
5 items, moves the total and its label, and flattens. `scripts/build_template.py`
builds the template from a reference PDF. CLI now writes the PDF (`--dry-run`
for summary only). Tests use a synthetic template built in code.

## Roadmaps

- [Diseño visual de la TUI: GRIMOIRE y temas retro](SPEC-TUI-DISENO.md).
- [TUI con Textual para el envío de facturas](SPEC-TUI-ENVIO.md).
- [Recibos por honorarios electrónicos: verificación en SOL, importación del
  PDF y automatización asistida](SPEC-TUI-RHE.md).

## Open questions
- Confirm the earliest rate start in the local configuration.
- Fecha and the total render in regular weight instead of bold (accepted).
- Long issuer addresses are not width-checked (the field wraps/clips).
