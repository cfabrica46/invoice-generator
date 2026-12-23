# Project Context

This project focuses on automating the generation of monthly administrative PDF invoices for professional services.

Currently, these invoices are manually edited and sent by email to request payment.

The following fields must be updated:

- **Invoice ID ("ID de Factura"):**
  follows the format `{prefix}-{n}`.

  By default, calculate the sequential number based
  on the selected billing period and a configured
  reference invoice number.

  Allow the user to override the calculated number
  through an optional CLI argument.

  The calculation must not require scanning
  historical PDF files.
- **Issue date ("Fecha"):** represents the invoice issuance date.
- **Service description ("Servicio"):** includes the professional service description and its corresponding monthly period.
- **Service amount:** determined by the billing period
  using configurable service rates with effective dates.
  The user can override the default amount through
  an optional CLI argument.
- **Additional items:** optional concepts such as bonuses, with their own descriptions and amounts.
- **Total amount ("Monto a Pagar"):** equals the sum of all service amounts and additional items.

The main service is always "Servicios Profesionales". The service period must be calculated from the selected month and year.

The goal is to reduce manual effort and prevent data entry errors while preserving the original PDF layout.

The PDF generator is independent of email delivery. The email TUI scope and
roadmap are defined in [docs/SPEC-TUI-ENVIO.md](docs/SPEC-TUI-ENVIO.md).
Tax document issuance is outside the scope of this project.

## Business Rules (Decided)

- Currency is USD (not printed on the invoice). Amounts are whole numbers
  (no cents), positive, and printed in Spanish format (`1.925`).
- Service rates are configured as `effective_from` billing periods; each rate
  applies until a later one starts. Actual rates belong in the local
  `config.toml`. A period before the first rate is an error
  unless the amount is overridden. `--amount` overrides the amount without
  changing the configured rates.
- Invoice number: `{prefix}-{n}` with a fixed prefix and no zero-padding
  (`TEST-100` in examples). `n` grows by one per calendar month from the
  reference set in the local `config.toml`. `--invoice-number` overrides it.
- Issue date defaults to today (`DD/MM/YYYY`); the billing period defaults to
  the current month.
- At most 5 additional items; item amounts must be positive.
- Month names are Spanish (`Septiembre`, not `Setiembre`).
- Output file: `output/{year}/{label}{Month}.pdf`, using the billing period.
  Existing files are never overwritten unless `--force` is passed.
- PDFs (including the template) and `config.toml` are git-ignored.
- PDF approach (validated by PoC): PyMuPDF filling an AcroForm template,
  drawing additional items as text, moving the total down per item, then
  flattening. Exact typography is not required; readability, correct
  alignment, and no overlapping elements are.
- Code layout: `invoice_generator/` holds PDF-independent business logic;
  the PDF layer must consume the `Invoice` object only.

## Engineering Principles

- Prefer simple solutions over unnecessary abstractions.
- Keep business logic separate from PDF manipulation and user interaction.
- Prefer readable, maintainable, and testable code.
- Introduce dependencies only when they provide clear value.
- Use exact decimal arithmetic for monetary calculations.
- Validate inputs and handle errors explicitly.

## Workflow

1. Understand the task and inspect the relevant repository state.
2. Load only the files and references relevant to the task.
3. Evaluate complexity, uncertainty, and risk:
   - Simple tasks: implement directly and validate.
   - Moderate or complex tasks: prepare an appropriate plan.
   - High-uncertainty tasks: perform a timeboxed exploratory spike.
   - High-risk tasks: establish explicit acceptance criteria, rigorous validation, and human approval before proceeding.
4. Implement the simplest suitable solution within the task scope.
5. Execute relevant automated tests and functional checks using synthetic or anonymized data.
6. Investigate validation failures, correct their causes, and rerun the relevant checks. Report blockers when further attempts do not make meaningful progress.
7. Report the changes, technical decisions, validation results, and remaining limitations.
8. Update [docs/STATUS.md](docs/STATUS.md) only when a deliverable is complete
   and its acceptance criteria have been verified. Keep the list of available
   features and the roadmap status brief.

## Autonomy

- Make reversible technical decisions within the task scope without requesting approval.
- Ask for clarification when an ambiguity affects business rules or acceptance criteria.
- Request approval before expanding the scope or performing high-risk or irreversible actions.
- Request approval when additional permissions or unauthorized network access are required.
- Document relevant assumptions and limitations.

## Constraints

- Never modify original PDF templates.
- Never silently overwrite existing output files.
- Use synthetic or anonymized data for tests and experiments.
- Do not expose personal information, company data, or credentials.
- Do not modify unrelated files or discard existing changes.
- Do not commit or push changes without approval.
- Do not send invoices or transfer documents to external services without authorization.

## Verification

When relevant to the task:

- Verify that the generated PDF contains the expected data.
- Verify service periods, monetary calculations, and total amounts.
- Verify that the generated PDF preserves the expected layout without overlapping elements or visible rendering issues.
- Verify that the original PDF template remains unchanged.
- Execute the relevant automated tests.
- Do not weaken test expectations merely to make tests pass.
- Report the checks performed, their actual results, and any checks that could not be executed.
- Never claim that an unexecuted check passed.
