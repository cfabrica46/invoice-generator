# Estado del proyecto

## Funcionalidades disponibles

- **CLI de facturación:** genera el PDF mensual desde una plantilla. Calcula
  la numeración y la tarifa por período, admite importes manuales y hasta cinco
  conceptos adicionales, y protege los archivos existentes.
- **TUI de facturación:** permite elegir el período por teclado y revisar el
  remitente, los destinatarios, el asunto, el cuerpo y la ruta del PDF. Genera
  la factura con los valores configurados si falta el PDF del período. Permite
  enviar un correo de prueba, enviar o simular el envío de una factura, registrar
  y corregir envíos manuales, y conciliar estados **Por verificar** tras revisar
  *Enviados*. SQLite conserva el historial.
- **Recibos por honorarios:** muestra el estado de factura y RHE por período.
  Permite consultar emitidos en SOL, preparar un borrador y revisar y archivar
  el PDF oficial, ya sea por captura asistida o por importación manual.

## [Diseño visual de la TUI](SPEC-TUI-DISENO.md)

- **D1 completa.** Base visual GRIMOIRE con paleta Pergamino nocturno y foco
  verificado en 80×24 y 120×36.
- **D2 completa.** Resumen fijo, correo desplazable y acciones compactas.
  Verificada con 100 destinatarios en ambos tamaños.
- **D3 completa.** Sobre animado al enfocar el correo (140 ms). Verificados
  cambios rápidos de foco y movimiento reducido.
- **D4 completa.** [Galería de cuatro maquetas](../README.md#galería-de-temas-retro)
  aprobada para integración. GRIMOIRE, QUEST, COMMAND y POCKET disponibles.
- **D5–D8 integradas.** `T` o `F2` abre el selector de temas. `P` abre la factura;
  `R` permite abrir el RHE local o consultar SOL. Interfaz revisada en 80×24,
  120×36 y 186×50. Confirmación de correo, consulta y captura tras emisión
  simulada verificadas en los cuatro temas con datos sintéticos.

## [Roadmap del MVP de envío](SPEC-TUI-ENVIO.md)

| Entrega | Estado |
| --- | --- |
| 1. TUI y vista previa | **Completa.** Verificada con un PDF sintético de noviembre, un PDF dañado y un período sin PDF. |
| 2. Confirmación y control de duplicados | **Completa.** Verificados la cancelación, el registro manual, el bloqueo entre instancias y la persistencia de **Enviado** y **Por verificar** con un transporte simulado. |
| 3. Integración con Google Workspace | Implementada; pendiente de verificar la autorización y la recepción real en Workspace. |
| 4. Puesta en uso mensual | **Completa.** [Guía mensual](../README.md#flujo-mensual), generación con la CLI y conciliación en la TUI verificadas con datos sintéticos. |

**OAuth en Workspace:** queda por confirmar si la organización permite
autorizar el cliente con `gmail.send`. Ese permiso puede estar restringido por
los [controles de API de Workspace](https://support.google.com/a/answer/7281227).

## [Roadmap de recibos por honorarios electrónicos](SPEC-TUI-RHE.md)

- **Entrega 1 completa.** Verificados en SOL el formulario hasta la vista
  preliminar sin emitir, la recuperación del PDF oficial por rango de fechas
  y la consulta del pago de un RHE existente.
- **Entrega 2 completa.** [Importación manual](../README.md#archivar-un-recibo-por-honorarios)
  verificada en 80×24 y 120×36 con PDF sintético, cancelación, varias descargas,
  destino ocupado y emisión en otro mes.
- **Entrega 3 completa.** [Consulta y borrador asistidos](../README.md#consultar-en-sol-y-preparar-el-rhe)
  probados en la TUI con datos sintéticos. En SOL se verificaron por separado
  el acceso con el Llavero, la búsqueda con emisión en otro mes y el
  autocompletado hasta **Preliminar** con configuración local, sin emitir.
- **Entrega 4 implementada.** Captura y revisión verificadas con un RHE
  existente en SOL y con una emisión simulada. El archivado conserva los
  bytes originales y requiere confirmar el período.

**Recuperación sin emitir:** búsqueda y descarga desde el detalle de un RHE
probadas con datos sintéticos. Falta validar el nuevo botón de descarga en SOL.

**Captura tras emitir:** en la prueba real Chrome descargó el PDF, pero la TUI
siguió esperando. Se archivó la descarga local y se verificó la copia byte a
byte. Queda diagnosticar la detección y validarla en la próxima emisión mensual
que corresponda.
