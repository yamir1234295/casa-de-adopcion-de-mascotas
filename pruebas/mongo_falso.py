"""MongoDB simulado en memoria SOLO para las pruebas automáticas (no se usa en la aplicación).

Permite ejecutar pruebas sin internet ni Atlas. Implementa únicamente lo que app.py necesita:
consultas con $or/$exists/$lt/$lte/$gt/$in/$ne y rutas con punto, y actualizaciones $set/$unset/$setOnInsert.
Cada operación es atómica (usa un candado), igual que una operación sobre un documento en MongoDB.
Una prueba con la base real (Atlas) sigue siendo necesaria antes de entregar.
"""
import copy
import sys
import threading
import types
import uuid
from datetime import datetime

_CANDADO = threading.RLock()


# ---------------------------------------------------------------- bson.ObjectId
class ObjectId:
    def __init__(self, valor=None):
        self._hex = (valor if isinstance(valor, str) else (str(valor) if valor else uuid.uuid4().hex[:24])).lower()

    @staticmethod
    def is_valid(valor):
        texto = str(valor)
        return len(texto) == 24 and all(c in "0123456789abcdef" for c in texto.lower())

    def __str__(self): return self._hex
    def __repr__(self): return f"ObjectId('{self._hex}')"
    def __eq__(self, otro): return isinstance(otro, ObjectId) and otro._hex == self._hex
    def __hash__(self): return hash(self._hex)
    def __lt__(self, otro): return self._hex < otro._hex


class PyMongoError(Exception): pass
class DuplicateKeyError(PyMongoError): pass


# ---------------------------------------------------------------- motor de consultas
_FALTA = object()


def _valores(doc, ruta):
    """Valores en una ruta con puntos; recorre listas de subdocumentos (como hace MongoDB)."""
    actuales = [doc]
    for parte in ruta.split("."):
        siguientes = []
        for actual in actuales:
            if isinstance(actual, list):
                for item in actual:
                    if isinstance(item, dict) and parte in item:
                        siguientes.append(item[parte])
            elif isinstance(actual, dict) and parte in actual:
                siguientes.append(actual[parte])
        actuales = siguientes
    return actuales


def _comparar(valor, operador, esperado):
    if operador == "$exists":
        return bool(valor is not _FALTA) == bool(esperado)
    if valor is _FALTA:
        return operador == "$ne"
    if operador == "$ne": return valor != esperado
    if valor is None: return False
    if operador == "$in": return valor in esperado
    if operador == "$gt": return valor > esperado
    if operador == "$gte": return valor >= esperado
    if operador == "$lt": return valor < esperado
    if operador == "$lte": return valor <= esperado
    raise NotImplementedError(operador)


def _coincide(doc, filtro):
    for clave, condicion in filtro.items():
        if clave == "$or":
            if not any(_coincide(doc, sub) for sub in condicion):
                return False
            continue
        valores = _valores(doc, clave) or [_FALTA]
        if isinstance(condicion, dict) and any(k.startswith("$") for k in condicion):
            for operador, esperado in condicion.items():
                if operador == "$exists":
                    if (valores[0] is not _FALTA) != bool(esperado): return False
                elif operador == "$ne":
                    if any(v == esperado for v in valores if v is not _FALTA): return False
                elif not any(_comparar(v, operador, esperado) for v in valores):
                    return False
        else:
            if not any(v is not _FALTA and (v == condicion) for v in valores):
                return False
    return True


def _poner(doc, ruta, valor):
    partes = ruta.split(".")
    for parte in partes[:-1]:
        doc = doc.setdefault(parte, {})
    doc[partes[-1]] = valor


def _quitar(doc, ruta):
    partes = ruta.split(".")
    for parte in partes[:-1]:
        doc = doc.get(parte, {})
    doc.pop(partes[-1], None)


def _aplicar(doc, cambios, insertando=False):
    for ruta, valor in cambios.get("$set", {}).items(): _poner(doc, ruta, copy.deepcopy(valor))
    for ruta in cambios.get("$unset", {}): _quitar(doc, ruta)
    if insertando:
        for ruta, valor in cambios.get("$setOnInsert", {}).items(): _poner(doc, ruta, copy.deepcopy(valor))


def _clave_orden(campo):
    def clave(doc):
        v = doc.get(campo)
        return (v is None, v if v is not None else 0)
    return clave


class _Resultado:
    def __init__(self, modificados=0, id_insertado=None):
        self.modified_count = modificados
        self.matched_count = modificados
        self.inserted_id = id_insertado


class _Cursor:
    def __init__(self, docs): self._docs = docs
    def sort(self, campo, sentido=1):
        self._docs.sort(key=_clave_orden(campo), reverse=(sentido == -1)); return self
    def limit(self, n): self._docs = self._docs[:n]; return self
    def __iter__(self): return iter(self._docs)


class Coleccion:
    def __init__(self):
        self.docs, self.unicos = [], []

    def create_index(self, claves, unique=False, **_):
        if unique and isinstance(claves, str): self.unicos.append(claves)
        return "indice"

    def insert_one(self, doc):
        with _CANDADO:
            for campo in self.unicos:
                if any(d.get(campo) == doc.get(campo) for d in self.docs):
                    raise DuplicateKeyError(campo)
            doc.setdefault("_id", ObjectId())
            self.docs.append(copy.deepcopy(doc))
            return _Resultado(id_insertado=doc["_id"])

    def _buscar(self, filtro): return [d for d in self.docs if _coincide(d, filtro)]

    def find_one(self, filtro=None, proyeccion=None):
        with _CANDADO:
            hallados = self._buscar(filtro or {})
            return copy.deepcopy(hallados[0]) if hallados else None

    def find(self, filtro=None, proyeccion=None):
        with _CANDADO:
            return _Cursor(copy.deepcopy(self._buscar(filtro or {})))

    def count_documents(self, filtro):
        with _CANDADO: return len(self._buscar(filtro))

    def update_one(self, filtro, cambios, upsert=False):
        with _CANDADO:
            hallados = self._buscar(filtro)
            if hallados:
                antes = copy.deepcopy(hallados[0]); _aplicar(hallados[0], cambios)
                return _Resultado(int(antes != hallados[0]))
            if upsert:
                nuevo = {k: v for k, v in filtro.items() if not k.startswith("$") and not isinstance(v, dict)}
                _aplicar(nuevo, cambios, insertando=True); self.insert_one(nuevo)
                return _Resultado(0, nuevo["_id"])
            return _Resultado(0)

    def update_many(self, filtro, cambios):
        with _CANDADO:
            n = 0
            for doc in self._buscar(filtro):
                antes = copy.deepcopy(doc); _aplicar(doc, cambios); n += int(antes != doc)
            return _Resultado(n)

    def find_one_and_update(self, filtro, cambios, return_document=None):
        with _CANDADO:                                   # buscar + cambiar en un solo paso atómico
            hallados = self._buscar(filtro)
            if not hallados: return None
            doc = hallados[0]
            antes = copy.deepcopy(doc)
            _aplicar(doc, cambios)
            return copy.deepcopy(doc if return_document == ReturnDocument.AFTER else antes)

    def delete_one(self, filtro):
        with _CANDADO:
            hallados = self._buscar(filtro)
            if hallados: self.docs.remove(hallados[0])
            return _Resultado(int(bool(hallados)))


class ReturnDocument:
    BEFORE, AFTER = False, True


class BaseDatos:
    def __init__(self): self._colecciones = {}
    def __getitem__(self, nombre): return self._colecciones.setdefault(nombre, Coleccion())
    def reiniciar(self):
        # Se vacían en el mismo objeto: app.py guardó referencias a estas colecciones al importarse.
        for coleccion in self._colecciones.values():
            coleccion.docs.clear()


class Cliente:
    def __init__(self, *args, **kwargs):
        self._bases = {}
        self.admin = types.SimpleNamespace(command=lambda *a, **k: {"ok": 1})
    def __getitem__(self, nombre): return self._bases.setdefault(nombre, BaseDatos())


class GridFSFalso:
    def __init__(self, *args, **kwargs): self._archivos = {}
    def put(self, datos, filename=None, **_): self._archivos[filename] = datos
    def find_one(self, filtro): return None
    def find(self, filtro): return []
    def delete(self, _id): pass


# ---------------------------------------------------------------- QR falso: guarda el texto que se codificó
TEXTOS_QR = []


def _qr_make(texto):
    from PIL import Image
    TEXTOS_QR.append(texto)
    return Image.new("RGB", (60, 60), "white")


def instalar():
    """Registra módulos falsos para que 'import app' funcione sin pymongo, bson, gridfs ni qrcode."""
    def modulo(nombre, **atributos):
        m = types.ModuleType(nombre); m.__dict__.update(atributos); sys.modules[nombre] = m; return m
    errores = modulo("pymongo.errors", PyMongoError=PyMongoError, DuplicateKeyError=DuplicateKeyError)
    modulo("pymongo", MongoClient=Cliente, ReturnDocument=ReturnDocument, errors=errores)
    modulo("bson", ObjectId=ObjectId)
    modulo("gridfs", GridFS=GridFSFalso)
    modulo("qrcode", make=_qr_make)
