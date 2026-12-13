# AORUS LCD Studio · 320×170

Aplicación de escritorio nativa para Windows (**portable standalone, sin navegador, sin Gigabyte Control Center, sin RGB Fusion y sin DLLs propietarias**) que unifica en una sola ventana:

- **Editor visual 320×170** (basado en [LCD Fitter](https://github.com/Iankan24/aorus-3070-gif-editor)): recorte interactivo con zoom (`1×–4×`), modos *Recortar* / *Ajustar* / *Estirar*, *chroma key* con cuentagotas por clic y tolerancia, relleno de color de fondo, multiplicador de velocidad (`0.25×–3×`), recorte de rango de frames y vista previa animada en mockup `LCD EDGE VIEW`.
- **Subida directa a la GPU por NVAPI** (basada en [aorus-3070-lcd-loader](https://github.com/Iankan24/aorus-3070-lcd-loader)): se comunica directo con `nvapi64.dll` (del driver de NVIDIA) por I²C a **100 kHz** seguros para tu **Gigabyte AORUS GeForce RTX 3070 MASTER** (`VEN_10DE&DEV_2484&SUBSYS_40691458`).

Acepta **GIFs animados**, **WebP** e **imágenes fijas (`PNG`, `JPG`, `BMP`)**, y también permite exportar el resultado editado a disco (`*_320x170.gif` o `.png`).

---

## Capturas de pantalla

### Editor de encuadre, zoom y recorte de frames
![Editor de encuadre y vista previa en vivo](docs/studio-crop.png)

### Chroma key (quitar color de fondo) y velocidad
![Chroma key y reemplazo de fondo](docs/studio-chroma.png)

---

## Descarga portable (Windows x64 — sin instalar Python)

1. Entrá a la sección **[Releases](../../releases/latest)** de este repositorio.
2. Descargá **`AORUS-LCD-Studio-win64.exe`** (o **`AORUS-LCD-Studio-win64-portable.zip`**).
3. Hacé doble clic para abrirlo — no requiere instalar Python ni ninguna librería externa (solo tener instalado el driver oficial de NVIDIA).

> El archivo `settings.json` con tus preferencias se guarda en la misma carpeta del ejecutable.

---

## Ejecutar desde código fuente (opcional)

- Requisitos: Windows x64, driver NVIDIA (`nvapi64.dll`), Python 3.10+ (64 bits con Tkinter) y `Pillow`:
  ```powershell
  pip install -r requirements.txt
  ```
- Abrí con doble clic `Abrir AORUS LCD Studio.bat` (o arrastrá un GIF/imagen encima, o ejecutá `pythonw studio.pyw`).
- Una vez que subís y guardás en la memoria de la GPU, podés cerrar la ventana: no queda ningún proceso en segundo plano. *(Nota: si tras un apagado completo vuelve al Chibi, ver más abajo.)*

---

## Notas importantes / Si vuelve a Chibi (`Mode 7`) tras cortar la corriente

Aunque AORUS LCD Studio guarda tu GIF en el banco flash SPI de la GPU y deja seleccionado el `Mode 6`, el **firmware stock `F2.3` de Gigabyte** tiene un bug de arranque en frío: después de un apagado completo o corte de corriente de la fuente, el MCU puede pisar el modo guardado (`0x0000F800`) y volver a **Chibi (`Mode 7`)** (el GIF igual sigue en memoria).

- **Sin tocar el firmware:** podés restaurar tu GIF reactivando el `Mode 6` con `AorusLcdController().set_mcu_mode(6)` o volviendo a subirlo desde la app.
- **Solución definitiva:** flashear el firmware `F2.3` parchado basado en [Otm02/aorus-rtx3070-master-lcd-fix](https://github.com/Otm02/aorus-rtx3070-master-lcd-fix).
  - **Atención si tu placa es rev 1.1 / MCU `HT32F12345` (`AP` de 41.812 B):** `Otm02` solo trae por defecto offsets para `AP1` (`HT32F12365`, 41.852 B, `IAP_ADDRESS1 = 70`). En tarjetas con `HT32F12345`, el bootloader responde en **`IAP_ADDRESS = 68` (`0x44`)**, los offsets desde `0x2572` van desplazados **`-0x24` bytes**, y si `Erase` falla con `rc=0x00000005` dejando el LCD sin responder en `0xC2`, alcanza con apagar Windows, cortar la fuente 1–2 minutos para descargar la SRAM del MCU y volver a encender (no se borra nada). Podés ver la tabla exacta de offsets para `AP` en [aorus-3070-lcd-loader](https://github.com/Iankan24/aorus-3070-lcd-loader#si-vuelve-a-chibi-mode-7-tras-apagar-o-cortar-la-corriente).

---

## Créditos y licencia

- Licencia **MIT** ([LICENSE](LICENSE)).
- Unifica el flujo de edición de [Iankan24/aorus-3070-gif-editor (LCD Fitter)](https://github.com/Iankan24/aorus-3070-gif-editor) y la subida directa sin DLLs de [Iankan24/aorus-3070-lcd-loader](https://github.com/Iankan24/aorus-3070-lcd-loader).
- Protocolo LCD y compresión RLE565 adaptados de [Otm02/aorus-rtx3070-master-lcd-fix](https://github.com/Otm02/aorus-rtx3070-master-lcd-fix) (MIT).
- Estructura `NV_I2C_INFO_V3` e IDs de `nvapi_QueryInterface` basados en hechos de protocolo de [OpenRGB](https://gitlab.com/CalcProgrammer1/OpenRGB) y [CodeTorchAI/AorusLcd](https://github.com/CodeTorchAI/AorusLcd).
- Proyecto independiente, no afiliado a Gigabyte ni a NVIDIA. Usalo bajo tu propia responsabilidad.
