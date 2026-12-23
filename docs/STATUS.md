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
