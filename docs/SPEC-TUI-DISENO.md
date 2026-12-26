# Diseño visual de la TUI · 8 bits y terminal de los 90

## Alcance

La primera dirección es **GRIMOIRE**: la lectura rápida de DOS y los marcos,
el cursor y el pixel art de un menú de RPG. La pantalla debe responder a tres
preguntas de un vistazo: ¿qué mes reviso?, ¿qué está pendiente?, ¿dónde está
el foco? El movimiento acompaña la respuesta del teclado, nunca la retrasa.

Este roadmap cubre presentación, prototipos e integración. Mandan las reglas de
[envío](SPEC-TUI-ENVIO.md) y [recibos](SPEC-TUI-RHE.md). Se conservan las
acciones, su disponibilidad, las confirmaciones, los atajos y el orden de Tab.
El selector y la apertura de PDF son acciones de la interfaz. Elegir un tema
no modifica los PDF, los correos, `config.toml` ni el historial de envío.

## Composición objetivo de GRIMOIRE

Esquema con datos ficticios. Los rótulos de teclas representan controles
existentes. El borde doble indica foco; la fila invertida indica selección.

```text
 ▄████▄  GRIMOIRE · Facturas                            ◇ SIMULACIÓN
╔═══ ◀ 2026 ▶ ═══╗ ┌─ Diciembre · Pendiente ──────────────────────────┐
║  01  Enero     ║ │ Factura: Disponible     RHE: Sin PDF local       │
║  02  Febrero   ║ │ Para: tesoreria@example.com                      │
║       …        ║ ├─ Vista previa ───────────────────────────────────┤
║  11  Noviembre ║ │ Adjunto: output/2026/EjemploDiciembre.pdf        │
║▶ 12  Diciembre ║ │ De: facturacion@example.com                      │
║                ║ │ Asunto: Factura Mes Diciembre                    │
║                ║ │                                                  │
║                ║ │ Estimados,                                       │
║                ║ │ Adjunto la factura correspondiente…              │
╚════════════════╝ └──────────────────────────────────────────────────┘
 [ Simular envío ]   [ Registrar envío manual ]   [ R · Recibo ]
 ↑↓ Mes     ←→ Año     Tab / Shift+Tab Cambiar foco     Q Salir
```

- Mantener visibles modo, período, estado de envío, factura, RHE y destinatario
  al desplazar el correo. Si hay muchos destinatarios, mostrar el primero y
  la cantidad restante; conservar la lista completa en el detalle.
- No inferir importe ni número de factura desde la tarifa o el período: el PDF
  puede tener valores manuales. Usar solo información disponible en la vista.
- En **80×24**, priorizar los doce meses, el resumen y las acciones. Reducir
  primero adornos y márgenes. En **120×36**, dedicar el espacio extra al correo
  y a rutas largas. El texto variable es literal y puede ocupar varias líneas.
- Distinguir `MANUAL`, `SIMULACIÓN` y `GMAIL · REAL` incluso sin color. Mostrar
  errores y bloqueos con texto. En diálogos, conservar Cancelar primero y
  mantener visibles las opciones de confirmación.

## Pergamino nocturno

| Uso | Color | Tratamiento |
| --- | --- | --- |
| Fondo / panel | `#101426` / `#202B45` | Azul tinta, superficies planas |
| Texto | `#F2E8CE` | Marfil, negrita solo para jerarquía |
| Marcos y etiquetas | `#D6AD60` | Oro antiguo, línea simple en reposo |
| Foco | `#FFCC66` | Ámbar, marco doble o control invertido y subrayado |
| Éxito | `#78C997` | Esmeralda y estado escrito |
| Revisión | `#FFD580` | Texto claro sin fondo de selección |
| Error | `#EF7878` | Coral y explicación legible |

Mantener un contraste mínimo de 4,5:1 entre el texto y su fondo, también en
la fila seleccionada. Usar bloques `▀▄█` sobre cuadrícula monoespaciada.
Evitar emoji y parpadeos.
Las transiciones de foco o pulsación duran 80–150 ms, se interrumpen con la
siguiente tecla y no desplazan texto. Con movimiento reducido, cambio inmediato.

## Cuatro experiencias para comparar

| Tema | Composición propuesta | Gesto visual distintivo |
| --- | --- | --- |
| GRIMOIRE | Libro abierto con índice anual y folio mensual en números romanos | Pergamino, lomo cosido, cinta granate, sello, vela y tintero |
| QUEST | Retrato del caballero mensajero y comandos a la izquierda, ficha y carta a la derecha | Yelmo con penacho, capa, carta sellada y castillo al atardecer |
| COMMAND | Directorio anual y visor de correo en dos paneles | Selección turquesa y leyenda de teclas estilo DOS |
| POCKET | Ficha mensual con pestañas Resumen, Carta y Acciones | LCD de cuatro verdes, icono en bloques y selección invertida |

La [galería interactiva](../README.md#galería-de-temas-retro) usa un selector
inferior para previsualizar cada composición sin tapar el contenido. Conserva
el mes y el caso sintético: factura disponible, RHE sin PDF local, envío
pendiente. Enter aplica durante la sesión y Esc restaura el tema anterior.
Los comandos de las maquetas no ejecutan operaciones.

En la galería, GRIMOIRE limita el libro a 122×34 y reserva los márgenes
para los objetos del escritorio. QUEST cambia el retrato completo por el
yelmo en espacios pequeños y añade el paisaje a partir de 36 filas.
Comprobar también 186×50 y alternar tamaños sin cerrar la galería.

## Integración operativa

Los cuatro temas comparten los mismos controles, validaciones y diálogos de
Textual. GRIMOIRE es el predeterminado. La TUI usa las paletas de
`invoice_generator/tui_themes.py`; la paleta Pergamino nocturno describe
la primera iteración, anterior al libro de páginas claras.

- `T` o `F2` abren el selector en la pantalla principal. Las flechas previsualizan
  con el mismo período, `Esc` restaura y `Enter` guarda en `.invoice-theme`
  junto al registro. Si no se puede guardar, la elección dura la sesión.
- En la TUI, ↑↓ recorre meses y ←→ cambia de año. En POCKET el foco controla
  las fichas; `Tab` pasa a la carta y después a las acciones. En QUEST se
  conserva visible el mes seleccionado al reducir la lista bajo el retrato.
- `P` revisa y abre la factura local. `R` presenta el número y los detalles
  del RHE archivado y permite abrirlo. Sin PDF, da acceso a la importación
  y al asistente de SOL. SOL es real incluso con correo simulado.
- La confirmación de emisión ocurre en Chrome. Tras consultar o emitir,
  archivar requiere confirmar el período. El estado del envío no cambia.
  Un envío pendiente de verificación sigue bloqueado al cambiar de tema.

## Roadmap y criterios de aceptación

| Entrega | Resultado | Cómo verificar |
| --- | --- | --- |
| D1 | Base visual GRIMOIRE | Paleta compartida por paneles, contenido y diálogos. Se distingue el foco de la selección al pulsar Tab. |
| D2 | Distribución adaptable | En ambos tamaños, al desplazar el correo se conserva el resumen; sin controles cortados ni solapamientos. |
| D3 | Movimiento y pixel art | Pulsaciones rápidas no acumulan animaciones. El estado final es idéntico sin movimiento. |
| D4 | Maquetas de QUEST, COMMAND y POCKET y del selector | Comparar las cuatro composiciones con el mismo caso sintético y elegir cuáles llevar a la TUI. |
| D5 | Revisión visual final | Revisar pantalla principal, confirmación, recibo y SOL en ambos tamaños; documentar la elección y los ajustes pendientes. |
| D6–D8 | Temas, selector y diálogos operativos | Los cuatro temas permiten revisar el correo, consultar el RHE y confirmar o cancelar sin perder el período. Reiniciar conserva el tema elegido. |

Para cada entrega ejecutable, usar `App.run_test` con datos sintéticos en
80×24 y 120×36. Recorrer mes, año, Tab, Shift+Tab, desplazamiento y Esc.
Revisar PDF ausente, válido y dañado, rutas largas, envío por verificar y
acciones deshabilitadas. Ejecutar `.venv/bin/python -m pytest tests/test_tui.py`.
Usar transportes simulados y diálogos con datos ficticios, sin envíos ni
consultas reales.
