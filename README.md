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

La TUI abre en el mes actual. El resumen distingue el **estado del correo**
de los PDF locales de **factura** y **RHE**. Un correo enviado no implica
que el RHE esté archivado. La ausencia del PDF local tampoco implica que
falte emitir el recibo.

| Tecla | Acción |
| --- | --- |
| ↑↓ en meses / ←→ | Elegir mes / cambiar año |
| `Tab` / `Shift+Tab` | Recorrer meses, carta y acciones disponibles |
| `P` | Abrir el PDF local de la factura del mes en el navegador |
| `R` | Revisar el RHE, abrir su PDF archivado o acceder a SUNAT SOL |
| `T` o `F2` | Previsualizar temas con las flechas, guardar con `Enter` o restaurar con `Esc` |
| `Q` | Salir |

**GRIMOIRE** abre el libro de cuentas por defecto. **QUEST** sitúa los
comandos bajo el mensajero, **COMMAND** muestra el directorio anual y
**POCKET** recorre Resumen, Carta y Acciones con `Tab`. El selector está
disponible en la pantalla principal cuando no hay envíos en curso. La
preferencia se guarda en `.invoice-theme` junto al registro SQLite y se
comparte entre correo real y simulado. Para omitir la transición del sobre
en GRIMOIRE y QUEST, ejecuta la TUI con `TEXTUAL_ANIMATIONS=none`.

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

### Archivar un recibo por honorarios

1. Selecciona el **mes del servicio**, aunque hayas cobrado en otro mes.
   Pulsa **R** para abrir **Recibo por honorarios**. La factura puede faltar.
   Si ya está archivado, revisa los datos y usa **Abrir PDF del RHE**.
2. Si necesitas recuperar el PDF, usa **Abrir SUNAT** y busca el recibo en
   **Consulta de emisores → Avanzada → Por rango de fechas**. Usa las fechas
   de emisión. Abre el número y elige **Descargar en Formato PDF**. Si la
   opción no aparece, amplía la ventana del navegador.
3. Desde **Cancelar**, pulsa **Shift+Tab** para pegar la ruta del PDF y
   pulsa **Enter** o **Importar PDF**.
   Revisa el número, fecha, receptor, moneda, honorarios y período. Confirma
   con **Archivar** o cancela con **Esc**.

La TUI comprueba el formato del recibo de SOL, no su validez tributaria.
Copia el PDF sin modificarlo a `output/{año}/RH-ACID-{Mes}.pdf` dentro del
directorio de salida configurado. No reemplaza archivos ni adjunta el RHE
al correo de la factura. La importación guarda el archivo incluso si el
envío de correo está en modo simulación.

### Recuperar un RHE emitido desde SOL

Si falta el PDF local, no necesitas la descarga anterior ni conocer su ruta.
Con Chrome y Playwright instalados:

1. Selecciona el mes del servicio y pulsa **R → Recuperar RHE emitido en SUNAT SOL**.
2. Inicia sesión en Chrome y revisa los emitidos. Abre el número del recibo
   correcto en la misma pestaña y deja visible **Descargar en Formato PDF**.
3. Vuelve a la TUI y pulsa **Descargar PDF del detalle**. La TUI solicita la
   descarga en Chrome y comprueba que el número del PDF coincide con el detalle.
4. Verifica receptor, fecha, importe y período. Pulsa **Archivar** para guardar
   el original. Si no corresponde ningún resultado, revisa todas las páginas y
   pulsa **Revisé: ninguno corresponde** para avanzar al siguiente tramo o
   terminar la consulta. Esta opción nunca prepara un borrador.

### Consultar en SOL y preparar el RHE

Se necesita Google Chrome y Playwright (`.venv/bin/python -m pip install -r requirements.txt`).
Para preparar borradores, copia el bloque `[rhe]` de `config.example.toml`
a `config.toml`, quita los `#` y sustituye los datos sintéticos. Pon el
nombre y dirección del receptor en `recipient` y usa para `payment_method`
la etiqueta exacta de SOL. No incluyas credenciales.

1. Elige el mes del **servicio** y pulsa **R → SUNAT SOL real · Consultar PDF / preparar RHE**.
   La consulta usa el portal real aunque el correo esté en simulación. Inicia
   sesión en la ventana de Chrome cuando SUNAT lo pida.
2. Revisa en Chrome todas las páginas de emitidos desde el día 1 del mes
   elegido hasta hoy (hora de Lima). Para intervalos largos, la TUI consulta
   tramos consecutivos de hasta 90 días. Si encuentras el RHE, abre su
   número y elige **Descargar en Formato PDF** en esa misma pestaña.
   Espera la confirmación de archivo en la TUI.
3. Solo si descartaste todos los resultados del tramo, pulsa **Revisé:
   ninguno corresponde**. Tras el último tramo, revisa el receptor, servicio,
   pago, moneda, fecha e inciso. Escribe el importe cobrado sin separador de
   miles (ejemplo: `1234.50`) y pulsa **Preparar hasta Preliminar**.
4. Comprueba el borrador en SOL. El asistente se detiene antes de **Emitir
   recibo**. Si decides emitir, pulsa tú **Emitir recibo** y descarga el PDF
   oficial en la misma pestaña. Deja el detalle abierto hasta que la TUI
   muestre los datos del PDF. **Esc** cierra Chrome durante la asistencia.

La captura asistida está verificada al recuperar un RHE existente. Tras una
nueva emisión está pendiente de validación real. Chrome conserva la descarga
original. La TUI comprueba el número y, si se preparó un borrador, también
la fecha, receptor, moneda e importe. Solo **Archivar** copia el PDF al mes
que confirmes. Si cancelas, puedes importar la descarga después.

Si Chrome termina la descarga tras emitir y la TUI sigue esperando, pulsa
**Ya descargué el PDF · Cerrar Chrome e importar**. Pega la ruta del PDF
y pulsa **Enter** para revisar el recibo antes de archivarlo.
Si hay varias descargas o se cierra Chrome,
usa **Importar PDF** con el archivo correcto. Si no lo tienes, busca el
comprobante desde **Consulta de emisores**. No emitas otro por un fallo de
descarga.

El asistente cubre servicios no gratuitos, sin documento, al contado y con
pago total. Si SOL pide elegir retención, cambia el neto o no se reconoce la
pantalla, revisa el caso en el portal. La ausencia de un PDF local no implica
que falte emitir. La opción **Abrir SUNAT** permite el recorrido manual.

#### Inicio de sesión opcional con el Llavero de macOS

Para automatizar el acceso con DNI en **SUNAT SOL real · Consultar PDF / preparar RHE**,
ejecuta una vez en tu Terminal:

```sh
/usr/bin/security add-generic-password -U -s invoice-generator.sunat-sol -a login -T "" -w
```

Cuando la Terminal pida la contraseña, escribe **los ocho dígitos del DNI,
dos puntos y la Clave SOL**, sin espacios adicionales. Repite el mismo valor
si pide confirmación. La entrada es oculta. Deja `-w` al final del comando:
no escribas el valor en la línea de comandos, en el TOML ni en el chat.
Para cambiar la clave, repite el comando.

La TUI consulta esa entrada solo al reconocer la pantalla de acceso de
SUNAT. macOS puede pedir autorización; usa **Permitir** para ese acceso.
Cuando se rellenen ambos campos, **marca la casilla de verificación de
SUNAT en Chrome** y completa el desafío si aparece. El asistente espera
la verificación y pulsa **Iniciar sesión** por ti. La aplicación usa los
datos en memoria y hace un intento por apertura de módulo.
Si el Llavero no está disponible, el formulario cambió, se activó
la depuración (`DEBUG` o `PWDEBUG`) o SUNAT requiere otro paso, continúa
manualmente en Chrome. **Abrir SUNAT** siempre usa el navegador habitual.

Para desactivar el acceso automático, elimina solo esta entrada:

```sh
/usr/bin/security delete-generic-password -s invoice-generator.sunat-sol -a login
```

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

## Galería de temas retro

```sh
.venv/bin/python -m invoice_generator.theme_gallery
```

Compara GRIMOIRE, QUEST, COMMAND y POCKET con datos ficticios en una terminal
de al menos 80×24. Usa ↑↓ para previsualizar, ←→ para cambiar de mes, `Enter`
para aplicar en la galería, `T` o `F2` para reabrir el selector y `Esc` para restaurar
el tema anterior. `Tab` recorre las fichas de POCKET. Con el selector cerrado,
↑↓ mueve el cursor de los menús de QUEST y POCKET. `Q` sale de la galería.

Son maquetas: los comandos de facturación son ilustrativos. La selección dura
hasta cerrar la galería y no cambia la aplicación de correo.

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
