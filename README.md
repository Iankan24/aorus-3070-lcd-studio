# AORUS LCD Studio · 320×170

Aplicación de escritorio nativa para Windows (sin navegador, sin Gigabyte Control Center, sin RGB Fusion y sin DLLs propietarias) que unifica en una sola ventana:

- **Editor visual 320×170** (basado en [LCD Fitter](https://github.com/Iankan24/iankan33)): recorte interactivo con zoom (`1×–4×`), modos *Recortar* / *Ajustar* / *Estirar*, *chroma key* con cuentagotas por clic y tolerancia, relleno de color de fondo, multiplicador de velocidad (`0.25×–3×`), recorte de rango de frames y vista previa animada en mockup `LCD EDGE VIEW`.
- **Subida directa a la GPU por NVAPI** (basada en [aorus-3070-gif-loader](https://github.com/Iankan24/aorus-3070-gif-loader)): se comunica directo con `nvapi64.dll` (del driver de NVIDIA) por I²C a **100 kHz** seguros para tu **Gigabyte AORUS GeForce RTX 3070 MASTER** (`VEN_10DE&DEV_2484&SUBSYS_40691458`).

Acepta **GIFs animados**, **WebP** e **imágenes fijas (`PNG`, `JPG`, `BMP`)**, y también permite exportar el resultado editado a disco (`*_320x170.gif` o `.png`).

---

## Requisitos

- Windows x64 con driver oficial de NVIDIA instalado (`nvapi64.dll`).
- Python 3.10+ (64 bits, con Tkinter incluido) y **una sola dependencia**:
  ```powershell
  pip install -r requirements.txt
  ```

## Uso rápido

1. Instalá `Pillow`:
   ```powershell
   pip install -r requirements.txt
   ```
2. Hacé doble clic en `Abrir AORUS LCD Studio.bat` (o arrastrá un GIF/imagen encima del `.bat`, o ejecutá `pythonw studio.pyw`).
3. Cargá tu archivo, encuadrá/editá en vivo mirando la vista previa del bisel `320×170`, y presioná **Subir directo al LCD** (o **Exportar archivo...** para guardarlo en tu PC).
4. Una vez guardado en la memoria de la GPU, podés cerrar la ventana: no queda ningún proceso en segundo plano.

---

## Créditos y licencia

- Licencia **MIT** ([LICENSE](LICENSE)).
- Unifica el flujo de edición de [Iankan24/iankan33 (LCD Fitter)](https://github.com/Iankan24/iankan33) y la subida directa sin DLLs de [Iankan24/aorus-3070-gif-loader](https://github.com/Iankan24/aorus-3070-gif-loader).
- Protocolo LCD y compresión RLE565 adaptados de [Otm02/aorus-rtx3070-master-lcd-fix](https://github.com/Otm02/aorus-rtx3070-master-lcd-fix) (MIT).
- Estructura `NV_I2C_INFO_V3` e IDs de `nvapi_QueryInterface` basados en hechos de protocolo de [OpenRGB](https://gitlab.com/CalcProgrammer1/OpenRGB) y [CodeTorchAI/AorusLcd](https://github.com/CodeTorchAI/AorusLcd).
- Proyecto independiente, no afiliado a Gigabyte ni a NVIDIA. Usalo bajo tu propia responsabilidad.
