# Cómo descargar e instalar NutriCraft

Esta guía está pensada para instalar y abrir NutriCraft en tu ordenador **sin conocimientos técnicos**, sin instalar Python y sin abrir ninguna terminal.

> **Importante durante esta prueba:** usa **casos inventados** (no introduzcas nombres, DNI ni datos reales de pacientes).

---

## 1. Qué fichero descargar según tu ordenador

Ve a la página de versiones (*Releases*) de NutriCraft en GitHub y descarga el instalador que corresponda a tu equipo:

- **Windows (10 u 11, 64 bits):** `NutriCraft-<versión>-windows-x64-setup.exe`
- **Mac con chip Apple Silicon (M1, M2, M3, M4):** `NutriCraft-<versión>-macos-arm64.dmg`
- **Mac antiguo con chip Intel:** `NutriCraft-<versión>-macos-x86_64.dmg` *(disponible cuando el runner `macos-13` de GitHub Actions está operativo; si solo ves `arm64`, consúltanos)*

**¿Cómo saber si tu Mac es Apple Silicon o Intel?**
Pulsa el icono de la manzana () arriba a la izquierda → **Acerca de este Mac**.
- Si pone **Chip: Apple M1/M2/M3/M4**, descarga `arm64`.
- Si pone **Procesador: Intel**, descarga `x86_64`.

[captura]

---

## 2. Instalación paso a paso

### En Windows
1. Haz doble clic en `NutriCraft-<versión>-windows-x64-setup.exe`.
2. La instalación se realiza **solo para tu usuario** (no pide contraseña de administrador).
3. Sigue el asistente y deja marcada la opción de acceso directo si la quieres en el menú Inicio o en el escritorio.

[captura]

### En Mac
1. Haz doble clic en el fichero `.dmg` descargado.
2. En la ventana que se abre, arrastra **NutriCraft** al icono de **Aplicaciones**.
3. Expulsa el disco virtual de NutriCraft y ábrelo desde **Aplicaciones**.

[captura]

---

## 3. Primer arranque (aviso por no tener firma digital)

Esta versión de prueba no incluye certificado de firma digital de pago, por lo que Windows o macOS mostrarán un aviso de seguridad la primera vez. Es normal:

### En Windows
1. Si aparece **«Windows protegió su PC»**, pulsa **«Más información»**.
2. A continuación pulsa **«Ejecutar de todas formas»**.

[captura]

### En Mac
1. Si aparece **«No se puede abrir NutriCraft porque no se puede verificar el desarrollador»**, pulsa **Cancelar**.
2. Abre **Ajustes del Sistema** → **Privacidad y seguridad**.
3. Baja hasta el mensaje sobre NutriCraft y pulsa **«Abrir igualmente»**.
4. Confirma con **«Abrir»**.

[captura]

---

## 4. Cómo funciona y privacidad

- Al abrir NutriCraft, espera unos segundos: **se abrirá automáticamente en tu navegador** (normalmente en `http://127.0.0.1:8501`).
- **Funciona sin internet.** Todo el cálculo se hace dentro de tu ordenador.
- **No envía ningún dato a ningún sitio.** La telemetría está desactivada por defecto.
- Los hogares que guardes se almacenan únicamente en tu carpeta personal de usuario (`~/.config/nutricraft`).

---

## 5. ¿Qué hacer si no se abre?

Si tras 60 segundos no se abre el navegador o aparece un error:
1. Comprueba si tienes antivirus o cortafuegos bloqueando `NutriCraft`.
2. Haz una captura de la pantalla o del mensaje que veas.
3. Envía un correo a la persona de contacto de la prueba indicando:
   - Sistema operativo (Windows 10/11 o macOS y versión).
   - Versión del instalador descargado.
   - La captura de pantalla del problema.
