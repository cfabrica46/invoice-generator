# Invoice generator

Generates the monthly "Factura" PDF from a template and a small config file.
It never reads historical invoices.

## Setup

From the project directory, using Python 3.11 or newer:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp -n config.example.toml config.toml     # then edit it (git-ignored)
.venv/bin/python scripts/build_template.py path/to/a/reference/invoice.pdf
```

If you already have `config.toml` and a template, keep them and skip the copy
and template build. Replace the synthetic values with your issuer, invoice
prefix and reference, rates, and output paths in `config.toml`.

`build_template.py` reads a reference invoice (an AcroForm PDF, never the
Canva-flattened one) and writes an empty `templates/invoice_template.pdf`.
The reference is not modified. PDFs are git-ignored.

## Usage

```sh
.venv/bin/python -m invoice_generator.cli                      # current month, today
.venv/bin/python -m invoice_generator.cli --period 2026-10 --date 28/10/2026
.venv/bin/python -m invoice_generator.cli --amount 3000        # override the rate
.venv/bin/python -m invoice_generator.cli --invoice-number 50
.venv/bin/python -m invoice_generator.cli --item "Bono Vacaciones=125"   # up to 5
.venv/bin/python -m invoice_generator.cli --dry-run            # summary only
.venv/bin/python -m invoice_generator.cli --force              # overwrite output
```

Output: `output/{year}/{label}{Month}.pdf`. Existing files are not overwritten
without `--force`.

## Correo de facturación

Copia la sección `[email]` de `config.example.toml` a tu `config.toml` y
configura la cuenta corporativa, los destinatarios de facturación y
`test_recipient` para las pruebas. Desde el directorio del proyecto, ejecuta:

```sh
.venv/bin/python -m invoice_generator.tui
```

La TUI abre en el mes actual. Usa ↑/↓ para recorrer los meses, ←/→ para
cambiar de año, `Tab` para pasar a las acciones y `q` para salir.

- **Enviar prueba** envía por Gmail un PDF sintético solo a `test_recipient`.
  Funciona sin un PDF de factura y no cambia el estado de ningún período.
- **Enviar factura** envía por Gmail el PDF del período seleccionado a los
  destinatarios de facturación. La vista previa muestra el correo y la ruta
  del PDF esperado.

Ambas acciones muestran los destinatarios y piden confirmación. Usa
**Registrar envío manual** para marcar como **Enviado** un período que ya
enviaste por tu cuenta, aunque el PDF ya no esté disponible.

Si registraste un período por error, revisa *Enviados* en la cuenta corporativa.
Solo si confirmas que el correo no salió, elige **Corregir registro** y luego
**Volver a Pendiente**. SQLite guarda la fecha de la corrección. Esta acción
solo está disponible para registros manuales.

Para probar el flujo de confirmación con un PDF sintético, ejecuta:

```sh
.venv/bin/python -m invoice_generator.tui --period 2026-11 --simulate
```

Elige **Simular envío** y luego **Confirmar**. `Esc` o **Cancelar** cierra la
confirmación sin registrar un envío. Los estados **Enviado** y **Por verificar**
bloquean nuevos intentos para ese período, incluso después de reiniciar.

Los registros SQLite quedan junto al archivo de configuración:
`invoice-delivery.sqlite3` para Gmail y el registro manual, e
`invoice-delivery-simulated.sqlite3` para la simulación. Para conservar el
historial, usa siempre el mismo `config.toml` y respalda la base con la TUI
cerrada. Cierra todas las instancias de la TUI antes de actualizar y deja los
archivos `.lock` junto a la base mientras se esté usando.

### Primer acceso a Gmail

1. En Google Cloud, habilita Gmail API y crea un cliente OAuth de tipo
   **Aplicación de escritorio**. La organización debe permitir que la cuenta
   corporativa autorice el cliente con el permiso `gmail.send`. Si la aplicación
   OAuth está en modo de prueba con audiencia externa, añade esa cuenta como
   usuario de prueba. Si Workspace bloquea el acceso, solicita al administrador
   que autorice el cliente.
2. Guarda el JSON descargado como `~/.config/invoice-generator/gmail/client.json`.
   Es la ruta que usa la TUI al abrirse sin argumentos. Ahí guardará también
   `token.json`. Si usas otro directorio fuera del repositorio, puedes
   indicarlo con `--gmail DIRECTORIO_OAUTH`.
3. La primera vez que confirmes un envío por Gmail, se abrirá el navegador.
   Autoriza la cuenta indicada en `[email].sender` y vuelve a la terminal.
   Para comprobar el acceso antes de enviar una factura, elige **Enviar prueba**
   con un destinatario autorizado.

Si cambias de cuenta o revocas el acceso, mueve `token.json` fuera del
directorio OAuth para volver a autorizar en el próximo envío.

### Flujo mensual

Antes del primer envío, abre la TUI, revisa *Enviados* en la
cuenta corporativa y usa **Registrar envío manual** para cada período que ya
enviaste fuera de la TUI. Navega por los años si hace falta. Confirma cada
registro; esos períodos quedarán bloqueados también en modo Gmail.

1. Abre la TUI y elige el mes y año de facturación. Si falta el PDF, usa
   **Generar factura**. Se usará la fecha de hoy, la numeración y la tarifa
   configuradas para el período. Si necesitas cambiar la fecha o el importe,
   o incluir conceptos adicionales, genera primero el PDF con la CLI.

   ```sh
   .venv/bin/python -m invoice_generator.tui
   ```

2. Revisa el remitente, los destinatarios, el asunto, el cuerpo y el PDF
   esperado. La TUI no reemplaza archivos existentes; si el PDF no se puede
   leer, revisa la ruta que muestra. Con el período **Pendiente** y el PDF
   listo, elige **Enviar factura** y confirma con **Enviar**.
3. Espera el resultado. **Enviado** indica que Gmail aceptó el correo y que
   su identificador quedó guardado en SQLite. Si el estado es **Por verificar**,
   concílialo antes de intentar otro envío de ese período.

### Resolver un envío Por verificar

1. En el período afectado, abre **Conciliar envío**. Si el intento sigue en
   curso en otra instancia, espera a que termine y vuelve a abrir la acción.
   La conciliación está disponible aunque falten las credenciales de Gmail.
2. Revisa *Enviados* en la cuenta corporativa. Busca el asunto
   `Factura Mes <Mes>` y comprueba la fecha, los destinatarios y el PDF del
   período: el asunto se repite todos los años. Si el resultado aún no está
   claro, cancela y vuelve a comprobar más tarde.
3. Elige **Marcar Enviado** si encuentras el correo. El período seguirá
   bloqueado. Si confirmas que no se envió, elige **Volver a Pendiente**;
   esto habilita otro intento si el PDF está disponible en modo Gmail y
   requiere una nueva confirmación de envío.

SQLite guarda la fecha y el resultado de cada conciliación. La revisión del
buzón se hace en Gmail; la aplicación conserva únicamente el permiso `gmail.send`.

### Enviar un correo de prueba desde la CLI

Configura `[email].test_recipient` en tu `config.toml` local. El comando usa
`[email].sender` como remitente y solo envía al destinatario de prueba.

```sh
.venv/bin/python -m invoice_generator.send_test \
  --oauth-dir ~/.config/invoice-generator/gmail
```

Revisa la dirección que muestra el comando y escribe `s` para confirmar. Se
adjunta un PDF sintético; el comando no lee facturas ni modifica SQLite. Si
Gmail acepta el correo, el comando imprime el identificador del mensaje.

Consulta el [estado del proyecto](docs/STATUS.md).

## Tests

```sh
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

Tests use a synthetic template and simulated email results. They cover
generating a PDF with the CLI and reconciling an uncertain send in the TUI
without contacting Gmail.

## Licence note

PyMuPDF is AGPL-licensed. Fine for private local use; review before sharing
this tool.
