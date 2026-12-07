# Huellitas - Casa de Adopción de Mascotas
## Descripción del proyecto
Huellitas es una aplicación web desarrollada para facilitar la adopción de mascotas. Su objetivo es conectar a las personas interesadas en adoptar con animales que necesitan un hogar, permitiendo consultar mascotas disponibles, registrarse y administrar solicitudes de adopción.
## Características principales
## Registro e inicio de sesión de usuarios.
  Catálogo de mascotas disponibles.
  Visualización de información y detalles de cada mascota.
  Carrito para agregar y quitar mascotas.
  Registro y consulta de solicitudes de adopción.
  Panel de administración para gestionar las solicitudes.
  Actualización del estado de las solicitudes.
  Sistema de reservas temporales para evitar que dos usuarios reserven la misma mascota.
  Liberación automática de mascotas cuando una reserva vence o se cancela.
  Generación de códigos QR para acceder a la información de la aplicación.
## Tecnologías utilizadas
  **Python:** lenguaje de programación principal.
  **Flask:** framework para desarrollar la aplicación web.
  **MongoDB Atlas:** base de datos en la nube.
  **HTML:** estructura de las páginas.
  **CSS:** diseño y estilos de la aplicación.
  **Git y GitHub:** control de versiones y almacenamiento del código.
  **Render:** alojamiento y publicación de la aplicación.
## Instalación y ejecución
Para ejecutar el proyecto localmente, sigue estos pasos:
1. Clona el repositorio:
git clone https://github.com/yamir1234295/casa-de-adopcion-de-mascotas.git
2. Entra a la carpeta del proyecto:
cd casa-de-adopcion-de-mascotas
3. Crea un entorno virtual:
python -m venv .venv
4. Activa el entorno virtual en visual:
.venv\Scripts\activate
5. Instala las dependencias:
python -m pip install -r requirements.txt
6. Configura las variables de entorno necesarias para la conexión con MongoDB Atlas y el funcionamiento de Flask.
7. Ejecuta la aplicación:
python app.py
8. Abre el navegador y visita:
http://127.0.0.1:5000
## Sistema de reservas temporales
La aplicación cuenta con un sistema de reservas temporales que permite apartar una mascota durante un periodo de tiempo limitado, de entre 3 y 5 minutos.
Durante ese tiempo, otro usuario no puede reservar la misma mascota. Si la reserva se confirma, se cancela o vence, el sistema actualiza su disponibilidad según corresponda
## Código QR
El proyecto incorpora códigos QR que permiten acceder a la aplicación mediante un enlace público. Esto facilita consultar la plataforma desde otros dispositivos.
## Base de datos
Se utiliza MongoDB Atlas para almacenar la información de los usuarios, las mascotas, las solicitudes y las reservas temporales.
## Despliegue
La aplicación está preparada para publicarse mediante Render, utilizando MongoDB Atlas como base de datos en la nube.
## Enlace de la aplicación:
https://crud-practica03.onrender.com/
## Autor
Proyecto desarrollado como trabajo final de la materia de Aplicaciones Web.
Integrantes:Yamir Abdiel López Pech
Angelli Guadalupe Noh Dzul
Proyecto: Huellitas - Casa de Adopción de Mascotas
 Objetivo
Desarrollar una plataforma web que facilite el proceso de adopción de mascotas mediante herramientas digitales, ofreciendo una experiencia sencilla para los usuarios y herramientas de administración para gestionar las solicitudes.


---

## SmartPass 360 (tercer parcial)

Capa final sobre la API de Huellitas: la solicitud confirmada genera un **pase digital con QR**, el personal lo **valida una sola vez**, un **tablero** resume los datos reales de MongoDB y el sitio es una **PWA instalable**.

### Flujo
1. El usuario inicia sesión, **aparta** la mascota (5 min, con contador) y **envía la solicitud**.
2. La API guarda la solicitud y crea un documento en la colección `pases` con `folio_publico` (ej. `HUE-A7K3QZ`), `token_qr`, estado `ACTIVO` y vigencia de 48 h (`VIGENCIA_PASE_HORAS` en `app.py`).
3. El usuario ve su pase en `/pase/<token>`. El QR contiene **solo ese enlace** (nada de contacto, contraseñas ni el documento completo).
4. El administrador abre `/validar`, escanea el QR (o escribe el folio) y la API decide: **ACEPTADO** (verde) o **RECHAZADO** (rojo; motivo exacto). Si falla la cámara o la conexión, avisa en amarillo.
5. `/tablero` muestra totales, gráfica y últimas validaciones directamente desde MongoDB.

### Estados del pase
`ACTIVO` → `UTILIZADO` (primer escaneo válido) · `VENCIDO` (pasó `vence_en`) · `CANCELADO` (solicitud rechazada o eliminada). Un pase nunca tiene dos estados a la vez ni vuelve a `ACTIVO`.
El doble uso se evita con **una sola operación atómica** (`find_one_and_update` con filtro `estado: "ACTIVO"`): si dos personas escanean a la vez, solo una logra el cambio.

### Rutas nuevas
| Método y ruta | Qué hace | Acceso |
|---|---|---|
| `POST /solicitudes/agregar` | (ya existía) ahora también crea el pase y redirige a él | Usuario con sesión |
| `GET /pase/<token>` | Pase digital con folio, estado y QR (solo consulta, no lo gasta) | Quien tenga el enlace |
| `GET /api/pase/<token>` | Estado en vivo del pase | Quien tenga el enlace |
| `GET/POST /consultar-pase` | Recuperar el pase con su folio | Público |
| `GET /validar` | Pantalla del escáner | Administrador |
| `POST /api/validar` | Valida un pase (`{"codigo": token \| enlace \| folio}`) | Administrador |
| `GET /tablero`, `GET /api/estadisticas` | Tablero y sus datos | Administrador |
| `/manifest.webmanifest`, `/sw.js`, `/offline` | PWA | Público |

### Colección `pases`
`folio_publico`, `token_qr`, `estado`, `creado_en`, `vence_en`, `utilizado_en`, `validado_por`, `solicitud_id`, `detalle` (solicitante y mascotas). Índices únicos en folio y token.

### Innovación elegida
- **Tablero que se actualiza solo** (consulta a la API cada 10 s) y **estado del pase en vivo**: el pase del usuario cambia a UTILIZADO sin recargar cuando lo escanean.
- **Compartir pase** con el menú nativo del celular y **guardar/imprimir** el pase.
- **Cuenta regresiva** de la reserva (5 min) y de la vigencia del pase.

### Variables de entorno (Render)
`MONGO_URI`, `SECRET_KEY`, `ADMIN_EMAIL`, `ADMIN_PASSWORD` y **`APP_BASE_URL`** (la URL pública, ej. `https://crud-practica03.onrender.com`; sin ella el QR apuntaría a localhost). En MongoDB Atlas, *Network Access* debe permitir la conexión desde Render.

### Probar
`python -m pip install pytest` y luego `python -m pytest pruebas -v` (usan un MongoDB simulado; ver `PRUEBAS.md`).
Instalar como app: abrir la URL de Render en Chrome (Android) → «Instalar app».
