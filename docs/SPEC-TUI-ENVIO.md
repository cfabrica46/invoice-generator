# MVP: envío de facturas desde la terminal

## Objetivo y alcance

Desde una TUI en Python con Textual, seleccionar un período facturado, revisar
el correo con su PDF y enviarlo desde Google Workspace tras una confirmación
explícita. Después del MVP se añadió **Generar factura** para períodos sin PDF.
La CLI sigue disponible para personalizar los datos de la factura. La
programación de envíos queda fuera de alcance.

El flujo de recibos por honorarios posteriores al cobro tiene su propia
[especificación y roadmap](SPEC-TUI-RHE.md).

## Reglas de envío

- El período `YYYY-MM` determina el mes del mensaje y la ruta del adjunto. La TUI
  reutiliza `BillingPeriod` y `output_path()`. Si el PDF no existe o no se puede
  leer, muestra la ruta esperada y bloquea el envío.
- El remitente y los destinatarios de facturación se toman de la configuración
  local. No se editan desde la vista previa.
- El asunto es `Factura Mes {{mes_capitalizado}}`. El mes se escribe en español,
  en minúsculas en el cuerpo y con inicial mayúscula en el asunto.
- El envío es manual y usa la API de Gmail con OAuth y el permiso `gmail.send`.
  Las credenciales se guardan fuera del repositorio.
- SQLite registra el estado por `YYYY-MM`. El período se reserva antes de
  contactar a Gmail para bloquear intentos simultáneos. Si Gmail acepta el
  correo, se guarda su identificador y se marca **Enviado**. Si el resultado
  es incierto, se marca **Por verificar** y se bloquea el reintento hasta
   comprobar el buzón; un rechazo confirmado sí permite reintentar. Tras
   revisar *Enviados*, se puede conciliar un intento que ya terminó:
   marcarlo **Enviado** si se encuentra el correo o devolverlo a **Pendiente**
   si se confirma que no salió. SQLite registra la decisión; si quedan dudas,
   se conserva **Por verificar**.
- Si se marcó un período como **Enviado** manualmente por error, se puede
  devolver a **Pendiente** después de revisar *Enviados* en la cuenta
  corporativa y confirmar que el correo no se mandó. SQLite conserva el
  historial de correcciones. Esta acción solo modifica registros manuales;
   los envíos aceptados o conciliados como **Enviado** y los estados **Por
   verificar** quedan fuera de ese flujo.

### Cuerpo del correo

```text
Estimados,

Adjunto la factura correspondiente al mes de {{mes}}.

Agradezco su atención y quedo a su disposición para cualquier
consulta adicional.

Saludos cordiales.
```

## Roadmap

| Entrega | Resultado | Criterio de aceptación |
| --- | --- | --- |
| **1. TUI y vista previa** | Pantalla de períodos navegable por teclado y vista previa del remitente, destinatarios, asunto, cuerpo y adjunto. | Con un PDF sintético de noviembre, la vista muestra `Factura Mes Noviembre` aunque sea otro mes. Para un período sin PDF, muestra la ruta esperada y el envío no está disponible. |
| **2. Confirmación y control de duplicados** | Confirmación explícita, registro local en SQLite y opción para registrar y corregir envíos manuales. Validación con un transporte simulado. | Cancelar no envía; dos instancias no envían el mismo período; tras reiniciar, **Enviado** y **Por verificar** siguen bloqueados. Una corrección confirmada devuelve un registro manual a **Pendiente** y queda en el historial. |
| **3. Integración con Google Workspace** | Autorización OAuth en el navegador y envío por Gmail con el PDF adjunto. | Un envío de prueba a un destinatario autorizado llega con el asunto, el cuerpo y el PDF esperados; la TUI guarda el identificador de Gmail. |
| **4. Puesta en uso mensual** | Instrucciones de instalación, primer acceso, registro de envíos previos y resolución de estados **Por verificar**. | Se puede completar el flujo sin editar código, conciliar un envío incierto tras revisar *Enviados* y seguir generando PDFs con la CLI. Las pruebas se ejecutan con datos sintéticos. |

En paralelo con la entrega 1, comprobar si Google Workspace permite autorizar
el cliente OAuth. Si requiere aprobación, se puede avanzar hasta la entrega 2
con el transporte simulado.
