# Sistema de Gestión OIRS y Satisfacción Usuaria
### Departamento de Salud Municipal de Padre Las Casas

Aplicación web institucional desarrollada en **Django 5.2** y **Django REST Framework** con persistencia híbrida (**MySQL** y **MongoDB**), orientada a la gestión integral de solicitudes de Oficina de Informaciones, Reclamos y Sugerencias (OIRS) y medición de satisfacción usuaria para la red de atención primaria municipal (**CESFAM, CECOSF y Postas de Salud Rural**).

---

## Tabla de Contenidos

1. [Descripción y Reglas de Negocio](#descripción-y-reglas-de-negocio)
2. [Arquitectura Tecnológica](#arquitectura-tecnológica)
3. [Estructura del Proyecto](#estructura-del-proyecto)
4. [Requisitos Previos](#requisitos-previos)
5. [Instalación y Configuración Local](#instalación-y-configuración-local)
6. [Variables de Entorno (.env)](#variables-de-entorno-env)
7. [Ejecución y Migraciones](#ejecución-y-migraciones)
8. [Mapa de Vistas y Rutas del Sistema](#mapa-de-vistas-y-rutas-del-sistema)
9. [Seguridad y Control de Versiones](#seguridad-y-control-de-versiones)

---

## Descripción y Reglas de Negocio

El sistema digitaliza y estandariza el ciclo de vida completo de las solicitudes ciudadanas ingresadas en los establecimientos de salud municipal de Padre Las Casas, incorporando trazabilidad normativa y control operacional:

* **Generación automática de folio único:** Identificación correlativa e irrepetible por cada solicitud ingresada.
* **Control de plazos legales (15 días hábiles):** Cálculo automático de fecha de vencimiento y semaforización visual de estado (*A tiempo*, *Por vencer*, *Vencida*).
* **Derivación interna y trazabilidad:** Asignación de solicitudes entre unidades clínicas o administrativas y referentes responsables.
* **Respaldo documental digitalizado:** Carga y asociación de documentos de respaldo por folio (`media/`).
* **Cierre oficial inmutable:** Registro de respuesta formal, medio de notificación y bloqueo de edición posterior para resguardo de auditoría.
* **Encuesta anónima de satisfacción usuaria:** Evaluación independiente sin almacenamiento de datos personales identificatorios (RUT, nombre o correo).
* **Auditoría NoSQL:** Registro desacoplado de eventos críticos del sistema y pruebas de conectividad en MongoDB.

---

## Arquitectura Tecnológica

| Capa / Componente | Tecnología | Función en el Sistema |
| :--- | :--- | :--- |
| **Backend Web & API** | Python 3.15.2 / Django 5.2.19 / DRF 3.18.3 | Lógica de negocio, vistas MVC, autenticación y endpoints REST |
| **Base de Datos Relacional** | MySQL (`mysqlclient` 2.3.1, `utf8mb4`) | Establecimientos, funcionarios, roles, solicitudes OIRS, derivaciones y respaldos |
| **Base de Datos No Relacional** | MongoDB / MongoDB Atlas (`pymongo` 4.20.0) | Colecciones `logs_auditoria_oirs` y `encuestas_satisfaccion` en `salud_padrelascasas` |
| **Despliegue en la Nube** | Railway + MongoDB Atlas (M0) | Hosting del servicio Django/MySQL y clúster NoSQL administrado en la nube |
| **Frontend & Plantillas** | HTML5, CSS3, Bootstrap 5, Django Templates | Interfaz responsiva basada en `base.html` y las 12 vistas del Manual |
| **Gestión de Configuración** | `python-decouple` 3.8 | Carga segura de credenciales y parámetros mediante archivo `.env` |

---

## Despliegue en la Nube (Railway + MongoDB Atlas)

El sistema mantiene compatibilidad total con ejecución local (`localhost:27017` y MySQL local) y con despliegue en la nube mediante variables de entorno, sin modificar el código fuente de `gestion_oirs/mongo_conector.py`.

### Base de datos NoSQL (MongoDB Atlas y Compass)
* **Entorno local:** Si `MONGO_URI` no está definida en el `.env`, el conector utiliza por defecto `mongodb://localhost:27017/` y la base de datos `salud_padrelascasas`.
* **Entorno en la nube (Railway):** Se utiliza un clúster gratuito **M0 en MongoDB Atlas** (región `sa-east-1`), con la biblioteca cliente **PyMongo (Sincrónico)** y acceso de red `0.0.0.0/0` habilitado en *Network Access* para permitir conexiones desde la IP dinámica de Railway.
* **Variables requeridas en Railway (servicio Django):**
  * `MONGO_URI`: Cadena de conexión `mongodb+srv://...` generada en Atlas (sin comillas adicionales ni credenciales expuestas en el repositorio).
  * `MONGO_DB_NAME`: `salud_padrelascasas`
* **Inspección visual con MongoDB Compass:** Compass no funciona como servidor en Railway, pero puede utilizarse desde el equipo local para auditar las colecciones en la nube (`logs_auditoria_oirs` y `encuestas_satisfaccion`) pegando la misma `MONGO_URI` de Atlas.

---

## Estructura del Proyecto

```text
Proyecto-cesfam/
├── gestion_oirs/               # Aplicación principal (modelos, formularios, vistas, API y conector NoSQL)
│   ├── migrations/             # Migraciones de esquema relacional
│   ├── admin.py                # Registro de modelos en el panel de administración Django
│   ├── forms.py                # Formularios de ingreso, derivación, cierre, digitalización y encuestas
│   ├── models.py               # Modelos relacionales MySQL y reglas de negocio
│   ├── mongo_conector.py       # Conector Singleton para MongoDB (auditoría y encuestas)
│   ├── serializers.py          # Serializadores de Django REST Framework
│   ├── urls.py                 # Rutas de vistas web y endpoints API
│   └── views.py                # Controladores web y ViewSet REST
├── motor_cesfam/               # Configuración central del proyecto Django
│   ├── settings.py             # Configuración de bases de datos, zona horaria, estáticos y media
│   └── urls.py                 # Enrutamiento raíz y servicio de archivos media en desarrollo
├── static/                     # Archivos estáticos (CSS, JS, imágenes institucionales)
├── templates/                  # Plantillas HTML (base.html y vistas del sistema)
├── .gitignore                  # Exclusión de entorno virtual (ambiente/), .env y archivos temporales
├── manage.py                   # Utilidad de administración de Django
├── README.md                   # Documentación del proyecto
└── requirements.txt            # Dependencias Python del proyecto