"""Pruebas automáticas de SmartPass 360 (casos T01-T08 de la guía y varios más).

Ejecutar desde la carpeta del proyecto:   python -m pytest pruebas -v
Usan un MongoDB simulado en memoria (pruebas/mongo_falso.py): comprueban la lógica de la aplicación,
pero NO sustituyen probar con MongoDB Atlas y con la URL publicada en Render.
"""
import os
import sys
import threading
from datetime import timedelta

import pytest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.dirname(AQUI))

import mongo_falso  # noqa: E402
mongo_falso.instalar()
os.environ.pop("MONGO_URI", None)
os.environ["APP_BASE_URL"] = "https://huellitas.ejemplo.test"

import app as huellitas  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402


@pytest.fixture(autouse=True)
def base_limpia():
    huellitas.base_datos.reiniciar()
    huellitas._indices_pases_listos = False
    mongo_falso.TEXTOS_QR.clear()
    yield


@pytest.fixture
def admin():
    huellitas.usuarios.insert_one({"nombre": "Admin", "email": "admin@huellitas.test", "rol": "admin",
                                   "password_hash": generate_password_hash("claveSegura1")})
    cliente = huellitas.app.test_client()
    r = cliente.post("/login", data={"email": "admin@huellitas.test", "password": "claveSegura1"})
    assert r.status_code == 302
    return cliente


_n = [0]


def visitante():
    """Usuario común con sesión iniciada (en tu proyecto hay que iniciar sesión para apartar mascotas)."""
    _n[0] += 1
    cliente = huellitas.app.test_client()
    r = cliente.post("/registro", data={"nombre": f"Visitante {_n[0]}", "email": f"v{_n[0]}@prueba.test",
                                        "password": "claveSegura1"})
    assert r.status_code == 302
    return cliente


def nueva_mascota(nombre="Luna", categoria="Perro", estado="Disponible"):
    return str(huellitas.alumnos.insert_one({"nombre": nombre, "categoria": categoria, "estado": estado}).inserted_id)


def solicitar(cliente, ids, nombre="María López", contacto="999 123 4567", apartar=True):
    """Recorrido del cliente: aparta cada mascota (5 min) y envía la solicitud."""
    if apartar:
        for id_ in ids:
            assert cliente.post(f"/reservar/{id_}").status_code == 302
    return cliente.post("/solicitudes/agregar", data={
        "nombre_solicitante": nombre, "contacto": contacto, "mensaje": "",
        "mascotas_json": __import__("json").dumps([{"id": i} for i in ids])})


def crear_pase_completo(cliente=None, **kw):
    cliente = cliente or visitante()
    id_ = nueva_mascota(**kw)
    r = solicitar(cliente, [id_])
    assert r.status_code == 302, r.get_data(as_text=True)
    token = r.headers["Location"].rsplit("/", 1)[1]          # la redirección lleva al pase recién creado
    return huellitas.pases.find_one({"token_qr": token}), cliente


def validar(cliente, codigo):
    return cliente.post("/api/validar", json={"codigo": codigo})


# ------------------------------------------------------------------ T01 / T02 / T03 : crear la reserva
def test_T01_reserva_correcta_guarda_pase_activo_en_la_base():
    cliente = visitante()
    id_ = nueva_mascota("Luna", "Perro")
    r = solicitar(cliente, [id_])
    assert r.status_code == 302 and "/pase/" in r.headers["Location"]
    pase = huellitas.pases.find_one({})
    assert pase["estado"] == "ACTIVO"
    assert pase["folio_publico"].startswith("HUE-") and len(pase["folio_publico"]) == 10
    assert len(pase["token_qr"]) >= 30 and pase["token_qr"] != pase["folio_publico"]
    assert pase["utilizado_en"] is None and pase["validado_por"] is None
    assert pase["vence_en"] - pase["creado_en"] == timedelta(hours=huellitas.VIGENCIA_PASE_HORAS)
    assert pase["detalle"]["mascotas"][0]["nombre"] == "Luna"
    assert r.headers["Location"].endswith(pase["token_qr"])
    assert huellitas.alumnos.find_one({"_id": huellitas.ObjectId(id_)})["estado"] == "En proceso"   # sigue bloqueándola


def test_T02_datos_incompletos_se_rechazan_y_no_crean_pase():
    cliente = visitante()
    id_ = nueva_mascota()
    r = solicitar(cliente, [id_], nombre="", contacto="")
    assert r.status_code == 400
    assert huellitas.pases.count_documents({}) == 0


def test_T03_mascota_no_disponible_no_crea_reserva_invalida():
    ocupada = nueva_mascota("Rocky", estado="En proceso")
    cliente = visitante()
    r = solicitar(cliente, [ocupada], apartar=False)       # sin apartar: no hay reserva vigente
    assert r.status_code == 400
    assert huellitas.pases.count_documents({}) == 0


def test_doble_reserva_el_segundo_visitante_no_puede_apartar_la_misma_mascota():
    id_ = nueva_mascota()
    a, b = visitante(), visitante()
    a.post(f"/reservar/{id_}")
    b.post(f"/reservar/{id_}")
    r = solicitar(b, [id_], apartar=False)
    assert r.status_code == 400 and huellitas.pases.count_documents({}) == 0


# ------------------------------------------------------------------ T04 / T05 / T06 : validación
def test_T04_primer_escaneo_acepta_y_cambia_a_utilizado(admin):
    pase, _ = crear_pase_completo()
    r = validar(admin, pase["token_qr"])
    assert r.status_code == 200 and r.json["resultado"] == "ACEPTADO"
    en_base = huellitas.pases.find_one({"_id": pase["_id"]})
    assert en_base["estado"] == "UTILIZADO"
    assert en_base["utilizado_en"] is not None
    assert en_base["validado_por"] == "admin@huellitas.test"
    assert "contacto" not in str(r.json) and "999" not in str(r.json)      # la respuesta no filtra datos personales


def test_T05_segundo_escaneo_rechaza_y_conserva_la_primera_hora(admin):
    pase, _ = crear_pase_completo()
    validar(admin, pase["token_qr"])
    primera = huellitas.pases.find_one({"_id": pase["_id"]})["utilizado_en"]
    r = validar(admin, pase["token_qr"])
    assert r.status_code == 409 and r.json["resultado"] == "RECHAZADO" and "UTILIZADO" in r.json["motivo"]
    assert r.json["utilizado_local"]
    assert huellitas.pases.find_one({"_id": pase["_id"]})["utilizado_en"] == primera


def test_T06_token_y_folio_inexistentes(admin):
    r = validar(admin, "token-que-no-existe")
    assert r.status_code == 404 and r.json["motivo"] == "PASE NO ENCONTRADO"
    assert validar(admin, "HUE-ZZZZZZ").status_code == 404


def test_T07_pase_vencido_se_rechaza_y_se_marca_vencido(admin):
    pase, _ = crear_pase_completo()
    huellitas.pases.update_one({"_id": pase["_id"]},
                               {"$set": {"vence_en": huellitas.ahora_utc() - timedelta(minutes=1)}})
    r = validar(admin, pase["token_qr"])
    assert r.status_code == 409 and r.json["motivo"] == "PASE VENCIDO"
    en_base = huellitas.pases.find_one({"_id": pase["_id"]})
    assert en_base["estado"] == "VENCIDO" and en_base["utilizado_en"] is None


def test_T08_pase_cancelado_se_rechaza_sin_modificarlo(admin):
    pase, _ = crear_pase_completo()
    solicitud = huellitas.solicitudes.find_one({})
    r = admin.post(f"/solicitudes/{solicitud['_id']}/editar", data={
        "nombre_solicitante": "María López", "contacto": "999 123 4567", "mensaje": "", "estado": "Rechazada"})
    assert r.status_code == 302
    assert huellitas.pases.find_one({"_id": pase["_id"]})["estado"] == "CANCELADO"
    r = validar(admin, pase["token_qr"])
    assert r.status_code == 409 and r.json["motivo"] == "PASE CANCELADO"
    assert huellitas.pases.find_one({"_id": pase["_id"]})["utilizado_en"] is None


def test_eliminar_solicitud_cancela_su_pase(admin):
    pase, _ = crear_pase_completo()
    solicitud = huellitas.solicitudes.find_one({})
    admin.post(f"/solicitudes/{solicitud['_id']}/eliminar")
    assert huellitas.pases.find_one({"_id": pase["_id"]})["estado"] == "CANCELADO"


# ------------------------------------------------------------------ reglas de seguridad y de uso
def test_dos_escaneos_a_la_vez_solo_uno_es_aceptado(admin):
    pase, _ = crear_pase_completo()
    resultados, tope = [], threading.Barrier(8)

    def escanear():
        cliente = huellitas.app.test_client()
        cliente.post("/login", data={"email": "admin@huellitas.test", "password": "claveSegura1"})
        tope.wait()
        resultados.append(validar(cliente, pase["token_qr"]).json["resultado"])

    hilos = [threading.Thread(target=escanear) for _ in range(8)]
    [h.start() for h in hilos]; [h.join() for h in hilos]
    assert resultados.count("ACEPTADO") == 1 and resultados.count("RECHAZADO") == 7


def test_solo_el_administrador_puede_validar_y_ver_estadisticas():
    pase, cliente = crear_pase_completo()
    assert validar(cliente, pase["token_qr"]).status_code == 403          # un visitante no valida su propio pase
    assert cliente.get("/api/estadisticas").status_code == 403
    assert cliente.get("/validar").status_code == 403                     # usuario común: sin permiso
    assert cliente.get("/tablero").status_code == 403
    anonimo = huellitas.app.test_client()
    assert anonimo.get("/validar").status_code == 302                     # sin sesión: lo manda a iniciar sesión
    assert anonimo.get("/tablero").status_code == 302
    assert validar(anonimo, pase["token_qr"]).status_code == 403
    assert huellitas.pases.find_one({"_id": pase["_id"]})["estado"] == "ACTIVO"


def test_abrir_el_pase_o_escanear_con_la_camara_del_celular_no_lo_gasta():
    pase, cliente = crear_pase_completo()
    for _ in range(3):
        assert huellitas.app.test_client().get(f"/pase/{pase['token_qr']}").status_code == 200
    assert huellitas.pases.find_one({"_id": pase["_id"]})["estado"] == "ACTIVO"


def test_el_qr_solo_lleva_el_enlace_con_el_token_sin_datos_personales():
    pase, cliente = crear_pase_completo(nombre="Luna")
    cliente.get(f"/pase/{pase['token_qr']}")
    contenido = mongo_falso.TEXTOS_QR[-1]
    assert contenido == f"https://huellitas.ejemplo.test/pase/{pase['token_qr']}"
    assert "María" not in contenido and "999" not in contenido and str(pase["solicitud_id"]) not in contenido


def test_la_pagina_del_pase_muestra_lo_necesario_y_no_el_contacto():
    pase, cliente = crear_pase_completo(nombre="Luna")
    html = huellitas.app.test_client().get(f"/pase/{pase['token_qr']}").get_data(as_text=True)
    assert pase["folio_publico"] in html and "ACTIVO" in html and "Luna" in html and "María" in html
    assert "López" not in html and "999 123 4567" not in html


def test_el_estado_del_pase_se_consulta_de_nuevo_y_cambia_tras_el_escaneo(admin):
    pase, cliente = crear_pase_completo()
    api = lambda: huellitas.app.test_client().get(f"/api/pase/{pase['token_qr']}").json   # noqa: E731
    assert api()["estado"] == "ACTIVO"
    validar(admin, pase["token_qr"])
    assert api()["estado"] == "UTILIZADO" and api()["utilizado_local"]


def test_el_validador_acepta_el_enlace_completo_del_qr_o_el_folio_en_minusculas(admin):
    p1, _ = crear_pase_completo(nombre="Uno")
    p2, _ = crear_pase_completo(nombre="Dos")
    assert validar(admin, f"https://huellitas.ejemplo.test/pase/{p1['token_qr']}?x=1").json["resultado"] == "ACEPTADO"
    assert validar(admin, p2["folio_publico"].lower()).json["resultado"] == "ACEPTADO"
    assert validar(admin, "").status_code == 400


def test_consultar_pase_por_folio():
    pase, _ = crear_pase_completo()
    cliente = huellitas.app.test_client()
    r = cliente.post("/consultar-pase", data={"folio": pase["folio_publico"].lower()})
    assert r.status_code == 302 and r.headers["Location"].endswith(pase["token_qr"])
    assert cliente.post("/consultar-pase", data={"folio": "HUE-NOEXIS"}).status_code == 200


def test_pase_inexistente_da_404_claro():
    r = huellitas.app.test_client().get("/pase/no-existe")
    assert r.status_code == 404 and "PASE NO ENCONTRADO" in r.get_data(as_text=True)


def test_enlace_al_pase_en_la_solicitud_solo_para_su_creador_o_el_admin(admin):
    pase, creador = crear_pase_completo()
    url = f"/solicitudes/{pase['solicitud_id']}"
    assert pase["token_qr"] in creador.get(url).get_data(as_text=True)
    assert pase["token_qr"] in admin.get(url).get_data(as_text=True)
    assert pase["token_qr"] not in huellitas.app.test_client().get(url).get_data(as_text=True)


# ------------------------------------------------------------------ tablero
def test_el_tablero_cuenta_igual_que_la_base(admin):
    cliente = visitante()
    pases = [crear_pase_completo(cliente)[0] for _ in range(6)]
    validar(admin, pases[0]["token_qr"])
    validar(admin, pases[1]["token_qr"])
    huellitas.pases.update_one({"_id": pases[2]["_id"]}, {"$set": {"vence_en": huellitas.ahora_utc() - timedelta(hours=1)}})
    sol3 = huellitas.solicitudes.find_one({"_id": pases[3]["solicitud_id"]})
    admin.post(f"/solicitudes/{sol3['_id']}/editar", data={
        "nombre_solicitante": "x", "contacto": "y", "mensaje": "", "estado": "Rechazada"})
    datos = admin.get("/api/estadisticas").json
    # Esperado a mano: 6 en total = 2 utilizados + 1 vencido + 1 cancelado + 2 activos
    assert (datos["total"], datos["utilizadas"], datos["vencidas"], datos["canceladas"], datos["activas"]) == (6, 2, 1, 1, 2)
    assert datos["mas_solicitado"] == {"nombre": "Perro", "total": 6}
    assert len(datos["ultimas_validaciones"]) == 2 and len(datos["recientes"]) == 6
    assert datos["total"] == sum(datos[k] for k in ("activas", "utilizadas", "vencidas", "canceladas"))
    assert admin.get("/tablero").status_code == 200 and admin.get("/validar").status_code == 200


def test_tablero_sin_datos(admin):
    d = admin.get("/api/estadisticas").json
    assert d["total"] == 0 and d["mas_solicitado"] is None and d["recientes"] == []


# ------------------------------------------------------------------ PWA
def test_pwa_manifiesto_service_worker_y_pagina_sin_conexion():
    c = huellitas.app.test_client()
    m = c.get("/manifest.webmanifest")
    assert m.status_code == 200 and "manifest+json" in m.content_type
    datos = m.get_json(force=True)
    assert datos["display"] == "standalone" and datos["start_url"] == "/" and datos["short_name"]
    tamanos = {i["sizes"] for i in datos["icons"]}
    assert {"192x192", "512x512"} <= tamanos
    for icono in datos["icons"]:
        assert c.get(icono["src"]).status_code == 200, icono["src"]
    sw = c.get("/sw.js")
    assert sw.status_code == 200 and "javascript" in sw.content_type and sw.headers["Service-Worker-Allowed"] == "/"
    off = c.get("/offline")
    assert off.status_code == 200 and "Sin conexión" in off.get_data(as_text=True)
    inicio = c.get("/").get_data(as_text=True)
    assert 'rel="manifest"' in inicio and "serviceWorker" in inicio


def test_horas_se_muestran_en_hora_de_cancun():
    from datetime import datetime, timezone
    assert huellitas.fecha_local(datetime(2026, 12, 11, 18, 30, tzinfo=timezone.utc)) == "11/12/2026 13:30"
