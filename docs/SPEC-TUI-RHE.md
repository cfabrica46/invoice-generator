# Recibos por honorarios electrónicos en la TUI

## Objetivo y alcance

Después de recibir el pago, el usuario selecciona el período del servicio e
inicia manualmente el flujo de Recibo por Honorarios Electrónico (RHE). SUNAT
Operaciones en Línea (SOL) emite el comprobante, y la TUI archiva únicamente el
PDF oficial. La confirmación fiscal queda en el portal de SUNAT. No hay
programación, emisión masiva ni cupo mensual en la TUI.

El RHE y la factura administrativa son documentos distintos. Para cada período
`YYYY-MM`, la TUI debe mostrar si la factura local está **Disponible**, **No
encontrada** o **No se puede leer**, reutilizando la comprobación del PDF que
ya hace la vista previa del correo. La factura sirve como referencia del mes;
su ausencia no impide importar un RHE ya emitido ni confirma que el pago esté
pendiente. El envío de la factura se rige por su
[especificación](SPEC-TUI-ENVIO.md); el RHE no se adjunta a ese correo.

## Flujo mensual

1. Seleccionar el mes y año del servicio. Si falta un RHE local utilizable, la
   acción **Recibo por honorarios** ofrece **Abrir SUNAT** e **Importar PDF**.
   Si el recibo ya se emitió, se puede ir directamente a la importación o
   recuperar el documento desde la consulta de emitidos de SOL. La ausencia
   de un archivo local no demuestra que falte emitir el comprobante.
2. Antes de preparar un borrador, consultar en SOL los RHE emitidos desde
   el primer día del mes del servicio hasta hoy en Lima. No consultar fechas
   futuras. Revisar los resultados con el usuario: la fecha de emisión no
   basta para asignar un período. Si el recibo existe, recuperar el PDF.
   Abrir el [servicio oficial de RHE](https://www.sunat.gob.pe/ol-ti-itrheopciones/RHESunat.htm)
   e iniciar sesión allí. Revisar el borrador oficial y confirmar la emisión
   en SUNAT. La TUI no pide ni guarda la Clave SOL. En macOS, el usuario
   puede habilitar el [acceso desde el Llavero](../README.md#inicio-de-sesión-opcional-con-el-llavero-de-macos).
   El asistente solo usa esa entrada en memoria para la pantalla oficial
   de acceso, espera que el usuario complete la verificación de seguridad
   de SOL y pulsa **Iniciar sesión** una vez. La confirmación fiscal es manual.
3. Descargar el PDF desde SOL. Al volver a la TUI, esta puede sugerir una
   descarga reciente si hay una coincidencia clara. Siempre se puede elegir
   el archivo manualmente. Antes de guardar, mostrar serie y número, fecha,
   receptor, moneda e importe, y pedir confirmación del período seleccionado.
   El período del servicio puede no figurar en el recibo y no se deduce de
   la fecha de emisión.
4. Copiar el PDF original, sin modificarlo, a
   `output/{año}/RH-ACID-{Mes}.pdf`, usando el directorio de salida configurado
   y el nombre del mes en español. Por ejemplo, un servicio de noviembre
   cobrado en diciembre queda en `output/2026/RH-ACID-Noviembre.pdf`.
   No guardar XML, sobrescribir archivos ni trasladar el archivo original.
   Mostrar **PDF disponible** solo si el recibo local se puede leer.

Un archivo dañado, un borrador o un PDF ajeno al flujo no se archivan como
RHE. La inspección local confirma que el archivo es legible y presenta los
datos esperados; no certifica su validez tributaria. Si la emisión o la
descarga queda incierta, consultar primero los recibos emitidos en SOL y
recuperar el PDF por serie y número cuando se conozcan, sin emitir otro
recibo por un fallo de descarga.

## Datos y validaciones

| Grupo | Tratamiento |
| --- | --- |
| Valores habituales | Configuración local editable: receptor, identificación «Sin documento», forma de pago al contado, concepto, moneda USD, observación e inciso A. Los valores reales no se incluyen en el repositorio. |
| Datos por emisión | Confirmar importe, fecha de emisión, medio de pago y opción de retención en el flujo oficial. El total de la factura y la retención del último RHE no se convierten en valores por defecto. |
| Datos de SUNAT | SOL asigna la serie y el correlativo. Los importes en letras, la retención aplicada y el neto se toman del documento oficial. SOL muestra los datos del emisor; el teléfono no fue editable en el caso probado. |

La [guía de emisión web de SUNAT](https://orientacion.sunat.gob.pe/sites/default/files/inline-files/Recibo_honorarios%20web.pdf)
describe el formulario, la confirmación y la descarga; la
[guía de tipos de comprobante](https://cpe.sunat.gob.pe/informacion_general/tipos_comprobantes_pago)
confirma la numeración automática. No se ha identificado una API pública
oficial para emitir RHE y obtener el PDF resultante. Las opciones verificadas
abajo corresponden al caso **Sin documento**, en USD y al contado.

## Entrega 1: verificación en SUNAT SOL

**Estado:** vista preliminar y recuperación del PDF verificadas en SOL.
La prueba del formulario se hizo con datos sintéticos, sin emitir.

El [menú oficial de RHE](https://www.sunat.gob.pe/ol-ti-itrheopciones/RHESunat.htm)
muestra **Emisión RHE**, **Consulta de emisores** y **Registro de pagos** como
opciones separadas. La [guía de emisión](https://www.gob.pe/1101-emitir-recibo-por-honorarios-electronico)
documenta la forma de pago al contado y la descarga en PDF tras emitir. La
[guía de consulta de recibos emitidos](https://www.gob.pe/institucion/sunat/pages/7986-consultar-informacion-de-mis-recibos-por-honorarios-y-notas-de-credito)
documenta la búsqueda por número de comprobante y, en la búsqueda avanzada,
por rango de fechas o usuario del servicio.

### Recorrido descrito por el usuario

1. Seleccionar **Al contado** y **Sin documento** e ingresar los datos del
   receptor. Verificar en SOL si nombre y dirección comparten campo.
2. Marcar **No** en servicio a título gratuito, completar la descripción,
   revisar la fecha del día y elegir inciso A, depósito en cuenta y USD.
   Ingresar el importe y revisar la retención y el neto que muestra SOL.
3. **Continuar** lleva a la vista preliminar. La prueba termina aquí, antes
   de **Emitir**. La descarga posterior a la emisión descrita por el usuario
   es distinta de la recuperación de un recibo existente.

### Comprobaciones con una sesión autorizada

- [x] **Receptor:** con **Al contado → Sin documento** aparece un único campo
  **Nombre o Razón Social del Usuario**, obligatorio, de 2 a 100 caracteres.
  No aparecen campos separados de dirección ni número de documento.
  Es necesario hacer clic en el selector de documento antes de elegir la
  opción. El clic inicializa campos de ubicación; al disparar únicamente el
  evento de cambio, SOL devolvió JSON inválido y no avanzó. Con la interacción
  completa, **Continuar** abrió el formulario del servicio.
- [x] **Servicio y pago:** SOL propuso servicio gratuito **No**, inciso **A**
  (también ofrece B), fecha del día con calendario y moneda **SOL**. La
  descripción es obligatoria (6 a 500 caracteres); la observación admite
  hasta 500 y se dejó vacía. El pago total estaba marcado **Sí**, con **No**
  deshabilitado. Se eligieron **Depósito en Cuenta** y **Dólar de Norte
  América**. Para este receptor solo apareció **No** en retención. Con el
  importe obligatorio `1234`, SOL mostró `1234.00`, retención `0.00` y
  total `1,234.00`; los dos últimos campos eran de solo lectura.
- [x] **Vista previa:** tras **Continuar** apareció un aviso informativo
  sobre retenciones y pagos, con botón **OK**. En **Preliminar** se revisaron
  receptor, identificación, descripción, fecha, inciso, moneda e importes.
  SOL mostró dirección y teléfono del emisor sin un campo de edición del
  teléfono en este recorrido. Se pulsó **Volver**, no **Emitir recibo**.
- [x] **Recuperación:** en **Consulta de emisores → Avanzada → Por rango de
  fechas**, seleccionar recibos, estado **Emitido** y fechas de inicio y fin
  en el calendario. **Buscar** admite un mismo día en ambos extremos. Pulsar
  la serie y número en la columna **NRO** abre el detalle. Elegir **Descargar
  en Formato PDF**. En la prueba, el panel de descarga estaba oculto a
  756 px de ancho y visible a 1366 px. Se abrió y renderizó localmente el
  PDF de una página y se verificaron serie, número, fecha, receptor, moneda
  e importe. El orden del texto extraído difiere del orden visual: para
  identificar serie y número fue necesario ordenar por posición en la página.
- [x] **Registro de pago:** la consulta de emitidos mostró saldo pendiente
  cero. En **Registro de pagos**, al buscar por serie y número se confirmó
  un pago por el importe completo en USD, con **Depósito en Cuenta**. No
  se modificó el registro. Consultar un recibo existente no permite deducir
  si SOL registró ese pago automáticamente o si se agregó después.

SOL volvió a pedir autenticación al cambiar de módulo durante la prueba.
El flujo asistido debe permitir que el usuario vuelva a iniciar sesión.

## Entrega 3: consulta previa y borrador asistido

Desde **R → SUNAT SOL real · Consultar PDF / preparar RHE**, Playwright abre Chrome con
un perfil temporal. Para un servicio de noviembre consultado el 24 de
diciembre, el intervalo inclusivo es del 1 de noviembre al 24 de diciembre.
Se dividen búsquedas largas en tramos de hasta 90 días, sin huecos ni
solapamientos. Cada tramo requiere revisar todos los resultados en SOL y
descartarlos explícitamente antes de avanzar. Un fallo de consulta bloquea
el borrador. Un período futuro no ofrece la consulta asistida.

Los [valores habituales](../README.md#consultar-en-sol-y-preparar-el-rhe)
se leen de `[rhe]`. El importe se solicita en cada recorrido. Se verifica la
fecha de hoy, el pago total y que SOL solo ofrezca retención **No** y calcule
retención cero y neto igual al importe. Cualquier diferencia requiere revisión
manual. La última acción automatizada es **Continuar** hacia **Preliminar**.

## Entrega 4: captura de la descarga

La captura se activa durante la revisión de emitidos y después de llegar a
**Preliminar**. El usuario controla **Emitir recibo** y **Descargar en Formato
PDF**. La TUI observa la descarga en la pestaña del asistente y usa el
identificador y la ruta final que comunica Chrome, sin explorar Descargas.
Comprueba que el PDF corresponde al único número visible en el detalle de
SOL. Tras preparar un borrador también exige que coincidan la fecha, el
receptor, la moneda y los honorarios. Reutiliza la confirmación del período
y el archivado manual. Una descarga incompleta, ambigua o no reconocida se
resuelve con importación manual o consulta de emitidos, sin reemitir.

Verificados la recuperación en la consulta real, el recorrido posterior a
una emisión simulada y la conservación de los bytes del PDF. Falta probar
la descarga inmediatamente posterior a una emisión mensual autorizada.

## Roadmap

| Entrega | Resultado | Criterio de aceptación |
| --- | --- | --- |
| **1. Verificar el flujo oficial** | Documentar el caso en SOL y la recuperación del PDF. | Revisar un borrador sin emitir, confirmar campos, opciones y validaciones del caso, y recuperar el PDF de un RHE existente autorizado desde la consulta de emitidos. |
| **2. Importar el PDF en la TUI** | Mostrar el estado de la factura y del RHE por período; importar y archivar el PDF. | Verificar meses con factura disponible, ausente o ilegible. Probar importación válida, cancelación, borrador, PDF dañado, varias descargas y destino ocupado. Un recibo emitido en otro mes queda en el período elegido, con los mismos bytes que el archivo de origen. |
| **3. Preparar la emisión** | Consultar emitidos hasta hoy, mostrar valores configurados y preparar el formulario en SOL. | Con datos sintéticos, verificar que no se buscan fechas futuras, que cada tramo exige revisión y que el autocompletado se detiene en el borrador y deja la emisión bajo control del usuario. |
| **4. Capturar la descarga oficial** | Si el navegador lo permite de forma fiable, archivar el PDF tras la confirmación del usuario. | Verificar durante una emisión mensual real autorizada que se captura solo el PDF de ese RHE. Ante una interrupción se puede recuperar el recibo sin volver a emitir; la importación manual sigue disponible. |

Las pruebas locales usan datos sintéticos o anonimizados. Las pruebas de la
TUI incluyen navegación por teclado en una terminal de 80×24 y en una ventana
amplia. La verificación en SOL requiere una sesión autorizada; la investigación
del formulario no implica emitir un comprobante.
