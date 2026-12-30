# Accesibilidad

[English](../ACCESSIBILITY.md) · **Español**

## Teclado

Todo se puede hacer sin ratón:

| Acción | Tecla |
|---|---|
| Recorrer los paneles (redes → chat → escritura → usuarios) | F6 |
| Ir a la ventana 1–9 | Alt+1 … Alt+9 |
| Ventana anterior / siguiente / siguiente sin leer | Ctrl+Re Pág / Ctrl+Av Pág / Alt+A |
| Paleta de comandos (ir a cualquier canal, acción o ajuste escribiendo) | Ctrl+P |
| Mostrar u ocultar el panel de redes / la lista de usuarios | F9 / F7 |
| Plegar / desplegar la red seleccionada en el panel de redes (o pulsar su flecha, o hacer doble clic) | ← / → |
| Mostrar la barra de menús si está oculta | Ctrl+Shift+M |
| Ir al campo de escritura | Ctrl+Shift+I |

Todos los atajos se pueden cambiar en *Preferencias → Atajos*.

## Lectores de pantalla

- Todos los controles tienen nombre accesible. Los botones de la cabecera y del campo de escritura son iconos,
  pero tienen nombre y descripción emergente («Mostrar/ocultar la lista de usuarios», «Insertar emoji»…).
- En la lista de ventanas, el contador de no leídos se dibuja como una burbuja, pero el lector oye «#canal,
  3 sin leer, con mención». En la lista de usuarios oye el rango y si está ausente («ana, operador»).
- Con *Anunciar menciones y privados al lector de pantalla* (activado por defecto), xIRC envía un aviso al lector
  cuando llega una mención o un mensaje privado.
- La conversación es texto seleccionable que el lector puede recorrer.
- La interfaz está en inglés y en español, y el primer arranque sigue el idioma del sistema.

xIRC usa la accesibilidad de Qt 6 (AT-SPI en Linux, UI Automation en Windows, NSAccessibility en macOS). No se ha
probado todavía con NVDA, VoiceOver ni Orca; si los usas, los informes de problemas son muy bienvenidos.

## Visión

- Todos los temas incluidos cumplen el contraste **WCAG 2.1 AA** (4,5:1) para todo el texto, incluidas las horas,
  los textos secundarios y los colores de nicks. Los temas personalizados y los colores de acento elegidos se
  corrigen automáticamente hasta llegar a ese mínimo. Una prueba automática lo comprueba en cada cambio.
- El foco del teclado se ve siempre (borde del color de acento en botones, casillas, listas y pestañas).
- Tema **Alto contraste** (*Ver → Tema de colores*, o *Herramientas → Temas*).
- *Escala de la interfaz* de 75 % a 300 % y tamaño de letra del chat y de la interfaz por separado.
- Fuente del chat configurable, incluida una monoespaciada.
- Los colores de nicks y de rangos se pueden desactivar o cambiar.
- El estado de los canales no depende solo del color: los mensajes nuevos se marcan en negrita y con un contador.
