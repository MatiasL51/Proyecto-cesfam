from datetime import datetime, timezone
from decouple import config
from pymongo import MongoClient, DESCENDING
from pymongo.errors import PyMongoError

# Configuración de conexión segura a MongoDB mediante variables de entorno (.env)
MONGO_URI = config('MONGO_URI', default='mongodb://localhost:27017/')
DB_NAME = config('MONGO_DB_NAME', default='salud_padrelascasas')


class MongoConector:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(MongoConector, cls).__new__(cls)
            try:
                cls._instance.client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=3000)
                cls._instance.db = cls._instance.client[DB_NAME]
            except PyMongoError as e:
                print(f"Error al inicializar cliente MongoDB: {e}")
                cls._instance.client = None
                cls._instance.db = None
        return cls._instance

    @classmethod
    def _obtener_coleccion(cls, nombre_coleccion):
        db = cls().db
        if db is None:
            raise PyMongoError("No hay conexión activa con la base de datos MongoDB.")
        return db[nombre_coleccion]

    @classmethod
    def registrar_log_auditoria(cls, documento_datos):
        """
        Inserta un documento en 'logs_auditoria_oirs' validando campos nulos,
        incorporando marca de tiempo UTC y preservando el esquema flexible.
        """
        try:
            coleccion = cls._obtener_coleccion('logs_auditoria_oirs')

            if not documento_datos or not isinstance(documento_datos, dict):
                raise ValueError("El documento de auditoría contiene datos nulos o formato inválido.")

            documento = dict(documento_datos)
            if 'fecha_registro' not in documento:
                documento['fecha_registro'] = datetime.now(timezone.utc).isoformat()

            resultado = coleccion.insert_one(documento)
            return str(resultado.inserted_id)

        except PyMongoError as e:
            print(f"Error de conexión o escritura en MongoDB: {e}")
            return None
        except ValueError as ve:
            print(f"Advertencia de validación: {ve}")
            return None

    @classmethod
    def registrar_evento_implementacion(cls, documento_datos):
        """
        Método alias para mantener compatibilidad con las vistas que
        invocan 'registrar_evento_implementacion'.
        """
        return cls.registrar_log_auditoria(documento_datos)

    @classmethod
    def consultar_log_por_criterio(cls, filtro):
        """
        Ejecuta consultas controladas manejando resultados vacíos o nulos
        cuando no se encuentran coincidencias en la colección.
        """
        try:
            coleccion = cls._obtener_coleccion('logs_auditoria_oirs')
            resultado = coleccion.find_one(filtro or {})
            if resultado is None:
                return {
                    "estado": "vacio",
                    "mensaje": "No se encontraron registros coincidentes o los parámetros son nulos.",
                }
            if '_id' in resultado:
                resultado['_id'] = str(resultado['_id'])
            return resultado
        except PyMongoError as e:
            return {"estado": "error", "mensaje": str(e)}

    @classmethod
    def obtener_ultimos_logs(cls, limite=50):
        """
        Recupera los registros más recientes de 'logs_auditoria_oirs' para la Vista 11.
        """
        try:
            coleccion = cls._obtener_coleccion('logs_auditoria_oirs')
            cursor = coleccion.find().sort('_id', DESCENDING).limit(int(limite))
            logs = []
            for doc in cursor:
                if '_id' in doc:
                    doc['_id'] = str(doc['_id'])
                logs.append(doc)
            return logs
        except PyMongoError as e:
            print(f"Error al consultar bitácora en MongoDB: {e}")
            return []

    @classmethod
    def registrar_encuesta_satisfaccion(cls, documento_encuesta):
        """
        Guarda encuestas anónimas no estructuradas en 'encuestas_satisfaccion_oirs' (Vista 9)
        y deja constancia de trazabilidad en la bitácora de auditoría.
        """
        try:
            coleccion = cls._obtener_coleccion('encuestas_satisfaccion_oirs')

            if not documento_encuesta or not isinstance(documento_encuesta, dict):
                raise ValueError("El documento de encuesta contiene datos nulos o formato inválido.")

            documento = dict(documento_encuesta)
            if 'fecha_registro' not in documento:
                documento['fecha_registro'] = datetime.now(timezone.utc).isoformat()

            resultado = coleccion.insert_one(documento)
            mongo_id = str(resultado.inserted_id)

            cls.registrar_log_auditoria({
                "establecimiento": documento.get("establecimiento", "Red Salud Padre Las Casas"),
                "evento": "REGISTRO_ENCUESTA_SATISFACCION",
                "folio_relacionado_mysql": None,
                "detalle_operacion": f"Encuesta anónima registrada (ID NoSQL: {mongo_id})",
            })

            return mongo_id
        except PyMongoError as e:
            print(f"Error al guardar encuesta en MongoDB: {e}")
            return None
        except ValueError as ve:
            print(f"Advertencia de validación en encuesta: {ve}")
            return None


# Instancia global compatible con el sistema
mongo_db = MongoConector()