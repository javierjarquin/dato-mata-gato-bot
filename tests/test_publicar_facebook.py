"""Facebook por la Graph API (tools/publicar_facebook.py), 29/11/2026."""
import importlib.util
import json
import sys
from datetime import datetime
from pathlib import Path

_TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(_TOOLS))
_spec = importlib.util.spec_from_file_location("publicar_facebook", _TOOLS / "publicar_facebook.py")
fb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fb)


def test_dos_al_dia_y_solo_cuando_llega_la_hora():
    reg = {"videos": {}, "lugares": {}}
    assert fb.lugar_de_hoy(reg, datetime(2026, 11, 30, 12, 59), False) is None
    assert fb.lugar_de_hoy(reg, datetime(2026, 11, 30, 13, 0), False) == ("2026-11-30 13:00", "nuevo")
    reg["lugares"]["2026-11-30 13:00"] = {"video": "a"}
    assert fb.lugar_de_hoy(reg, datetime(2026, 11, 30, 18, 0), False) is None
    assert fb.lugar_de_hoy(reg, datetime(2026, 11, 30, 19, 5), False) == ("2026-11-30 19:00", "guardado")
    reg["lugares"]["2026-11-30 19:00"] = {"video": "b"}
    assert fb.lugar_de_hoy(reg, datetime(2026, 11, 30, 23, 0), False) is None  # nunca un tercero


def test_lo_de_ayer_no_se_repone():
    reg = {"videos": {}, "lugares": {}}  # ayer no salió nada (PC apagada)
    assert fb.lugar_de_hoy(reg, datetime(2026, 12, 1, 9, 0), False) is None


def test_adelantar_toma_el_siguiente_de_hoy():
    reg = {"videos": {}, "lugares": {"2026-11-30 13:00": {"video": "a"}}}
    assert fb.lugar_de_hoy(reg, datetime(2026, 11, 30, 9, 0), True) == ("2026-11-30 19:00", "guardado")


def test_lugar_perdido_no_se_reintenta():
    reg = {"videos": {}, "lugares": {"2026-11-30 13:00": {"perdido": True, "intentos": 4}}}
    assert fb.lugar_de_hoy(reg, datetime(2026, 11, 30, 14, 0), False) is None


def _video(tmp_path, nombre, titulo):
    g = tmp_path / nombre / "guion.json"
    g.parent.mkdir()
    g.write_text(json.dumps({"titulo": titulo}), encoding="utf-8")
    return (tmp_path / f"{nombre}.mp4", g)


def test_una_serie_sale_en_orden(tmp_path):
    p3 = _video(tmp_path, "c3", "Caso Ariadna Fernanda (3/3)")
    p2 = _video(tmp_path, "c2", "Caso Ariadna Fernanda (2/3)")
    p1 = _video(tmp_path, "c1", "Caso Ariadna Fernanda (1/3)")
    otro = _video(tmp_path, "o", "Otro caso (1/2)")
    cola = [otro, p2, p1, p3]
    assert fb.primera_parte(p3, cola) == p1
    assert fb.primera_parte(p3, [p2, p3]) == p2
    suelto = _video(tmp_path, "s", "¿Por qué mi bebé hipa?")
    assert fb.primera_parte(suelto, cola + [suelto]) == suelto


def test_cada_canal_solo_con_su_propia_pagina(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("FACEBOOK_PAGE_ID=dmg\nFACEBOOK_PAGE_TOKEN=t-dmg\n")
    (tmp_path / ".env.papasia").write_text("TELEGRAM_BOT_TOKEN=x\n")
    monkeypatch.setattr(fb.pz, "RAIZ_BOT", tmp_path)
    assert fb.credenciales(fb.pz.Canal("datomatagato")) == ("dmg", "t-dmg")
    assert fb.credenciales(fb.pz.Canal("papasia")) is None  # nunca hereda la página de DMG


def _archivado(tmp_path, lote, guion, dias):
    c = fb.pz.Canal("datomatagato")
    c.lotes = tmp_path / "lotes"
    mp4 = c.lotes / lote / "v.mp4"
    mp4.parent.mkdir(parents=True, exist_ok=True)
    mp4.write_bytes(b"x")
    g = tmp_path / f"g-{lote}.json"
    g.write_text(json.dumps(guion), encoding="utf-8")
    import os
    import time
    viejo = time.time() - dias * 86400
    os.utime(mp4, (viejo, viejo))
    return c, mp4, g


def test_no_salen_pruebas_ni_datos_sin_verificar_ni_actualidad_vieja(tmp_path):
    import time
    ahora = time.time()
    casos = [
        ("poc-voz-javier-135", {"titulo": "a"}, 40, "lote de prueba"),
        ("2026-09-18", {"titulo": "b", "verificar_antes_de_publicar": ["año exacto"]}, 60, "tiene datos por verificar"),
        ("viral-20261017-0514", {"titulo": "c"}, 40, "tema de actualidad con más de 3 días"),
        ("todos-20261122-2156", {"titulo": "d", "_schema": {"vigencia": "conversacion"}}, 7,
         "tema de actualidad con más de 3 días"),
        ("todos-20261128-2100", {"titulo": "e", "_schema": {"vigencia": "conversacion"}}, 1, None),
        ("2026-09-20", {"titulo": "f", "_schema": {"vigencia": "perenne"}}, 70, None),  # true crime viejo sí
    ]
    for lote, guion, dias, esperado in casos:
        c, mp4, g = _archivado(tmp_path, lote, guion, dias)
        assert fb.motivo_para_no_publicar(c, mp4, g, ahora) == esperado, lote


# ---------- texto para Facebook ----------

def test_texto_abre_con_gancho_cierra_con_pregunta_de_la_voz_y_3_hashtags():
    d = {"titulo": "Caso Gisela Mota", "gancho": "LA MATARON AL DÍA SIGUIENTE",
         "hashtags": ["#CasosReales", "#Morelos", "#Temixco", "#DatoMataGato"],
         "planos": [{"narracion": "Era alcaldesa. ¿Y sabes qué? Duró un día."},
                    {"narracion": "¿Quién ganó con su muerte?"}]}
    t = fb.texto_facebook("datomatagato", d)
    assert t.startswith("LA MATARON AL DÍA SIGUIENTE · Caso Gisela Mota")
    assert "¿Quién ganó con su muerte? Te leo en los comentarios." in t  # no la muletilla
    assert t.endswith("#DatoMataGato #CasosReales #Morelos")  # la del canal primero, máximo 3


def test_prefiere_la_pregunta_a_quien_ve_y_no_repite_el_titulo():
    d = {"titulo": "¿Por qué tu bebé hipa tanto?", "hashtags": [],
         "escenas": [{"texto": "¿Por qué tu bebé hipa tanto después de comer?"},
                     {"texto": "¿Qué pasa por dentro cuando el diafragma se mueve?"},
                     {"texto": "¿A ti también te pasa en cada toma?"}]}
    assert fb.pregunta_a_quien_ve(d) == "¿A ti también te pasa en cada toma?"


def test_papasia_siempre_cierra_con_el_aviso_del_pediatra():
    t = fb.texto_facebook("papasia", {"titulo": "¿Es normal?", "descripcion": "Lo que dice la AAP.",
                                      "hashtags": ["#Bebes"]})
    assert fb.AVISO_PEDIATRA in t
    assert "¿A tu bebé también le pasa?" in t
    t2 = fb.texto_facebook("papasia", {"titulo": "x", "descripcion": "Esto no sustituye a tu pediatra."})
    assert fb.AVISO_PEDIATRA not in t2  # no lo repite


def test_si_la_descripcion_ya_pregunta_no_agrega_otra():
    t = fb.texto_facebook("datomatagato", {"titulo": "Doce uvas",
                                           "descripcion": "La historia. ¿Tú también las comes a prisa?"})
    assert t.count("¿") == 1


def test_comentario_con_las_ligas_de_las_fuentes():
    d = {"_schema": {"fuentes": {"a": "https://uno.mx/nota (página abierta, 22/09/2023)",
                                 "b": "texto https://dos.gob.mx/x.html.", "c": "https://uno.mx/nota"}},
         "fuentes": ["https://tres.org/y", "https://cuatro.org/z"]}
    assert fb.comentario_fuentes(d).splitlines()[1:] == ["https://uno.mx/nota", "https://dos.gob.mx/x.html",
                                                          "https://tres.org/y"]
    assert fb.comentario_fuentes({"titulo": "sin fuentes"}) is None


def test_token_encuentra_la_pagina_por_id_aunque_no_cambie_el_nombre(tmp_path, monkeypatch):
    """29/11/2026: la página de papasia seguía llamándose "Construyeconia" en revisión."""
    (tmp_path / ".env").write_text("META_APP_ID=a\nMETA_APP_SECRET=b\n")
    (tmp_path / ".env.papasia").write_text("FACEBOOK_PAGE_ID=1033814663141820\n")
    monkeypatch.setattr(fb.pz, "RAIZ_BOT", tmp_path)
    respuestas = {"oauth/access_token": {"access_token": "largo"},
                  "me/accounts": {"data": [{"id": "1033814663141820", "name": "Construyeconia", "access_token": "tp"},
                                           {"id": "1135273543012455", "name": "Datomatagato", "access_token": "td"}]}}
    monkeypatch.setattr(fb, "graph", lambda m, url, campos=None, **k: next(v for c, v in respuestas.items() if c in url))
    fb.sacar_token([fb.pz.Canal("papasia"), fb.pz.Canal("datomatagato")], "corto", None)
    assert "FACEBOOK_PAGE_TOKEN=tp" in (tmp_path / ".env.papasia").read_text(encoding="utf-8")
    assert "FACEBOOK_PAGE_TOKEN=td" in (tmp_path / ".env").read_text(encoding="utf-8")


def test_horarios_y_filtro_por_canal(tmp_path, monkeypatch):
    """29/11/2026, Javier: Dato Mata Gato con 3 al día y todos los videos; papasia sigue igual."""
    (tmp_path / ".env").write_text("FACEBOOK_HORARIOS=19:00 guardado,10:00 guardado,13:00 nuevo\n"
                                   "FACEBOOK_FILTRAR=0\n")
    (tmp_path / ".env.papasia").write_text("")
    monkeypatch.setattr(fb.pz, "RAIZ_BOT", tmp_path)
    dmg, papa = fb.pz.Canal("datomatagato"), fb.pz.Canal("papasia")
    assert fb.lugares_de(dmg) == [("10:00", "guardado"), ("13:00", "nuevo"), ("19:00", "guardado")]
    assert fb.lugares_de(papa) == fb.LUGARES and fb.filtra(papa) and not fb.filtra(dmg)
    reg = {"videos": {}, "lugares": {"2026-11-30 10:00": {"video": "a"}, "2026-11-30 13:00": {"video": "b"}}}
    assert fb.lugar_de_hoy(reg, datetime(2026, 11, 30, 19, 0), False, fb.lugares_de(dmg)) == \
        ("2026-11-30 19:00", "guardado")  # el tercero del día


def test_programa_por_adelantado_menos_lo_en_vivo():
    """29/11/2026: Facebook publica solo lo programado (hasta 29 días); "nuevo" de DMG va en vivo."""
    lugares = [("10:00", "guardado"), ("13:00", "nuevo"), ("19:00", "guardado")]
    reg = {"videos": {}, "lugares": {"2026-11-30 10:00": {"video": "x", "programado_fb": True}}}
    ahora = datetime(2026, 11, 29, 21, 0)
    f = fb.lugares_por_programar(reg, ahora, lugares, 2, {"nuevo"})
    assert [(k, t) for k, t, _ in f] == [("2026-11-30 19:00", "guardado"), ("2026-12-01 10:00", "guardado"),
                                         ("2026-12-01 19:00", "guardado")]
    todo = fb.lugares_por_programar({"videos": {}, "lugares": {}}, datetime(2026, 11, 30, 12, 50), lugares, 0, set())
    assert [k for k, _, _ in todo] == ["2026-11-30 19:00"]  # 13:00 está a menos de 20 min


def test_lo_que_ya_esta_en_la_pagina_no_se_repite(tmp_path, monkeypatch):
    """29/11/2026, Javier: "lleva un conteo... para que no cometas el error de repetir"."""
    c = fb.pz.Canal("datomatagato")
    c.raiz = tmp_path
    monkeypatch.setattr(fb, "registro_de", lambda canal: tmp_path / "facebook_publicados.json")
    pagina = {"data": [{"id": "1", "title": "Caso Gisela Mota", "created_time": "2026-11-30T01:00:00+0000"},
                       {"id": "2", "title": "", "description": "El día que Yucatán mató a los dinosaurios\n\n#x"},
                       {"id": "3", "title": "Caso Ariadna Fernanda (3/3)"}]}
    monkeypatch.setattr(fb, "graph", lambda *a, **k: pagina)
    reg = {"videos": {"casoariadnafernanda33": {"videoId": "3"}}, "lugares": {}}
    assert fb.sincronizar(c, "pag", "tok", reg) == 2
    assert {"casogiselamota", "eldiaqueyucatanmatoalosdinosaurios"} <= set(reg["videos"])
    assert fb.sincronizar(c, "pag", "tok", reg) == 0  # la segunda vez no anota nada


def test_guardia_no_sube_lo_que_ya_esta_en_el_registro(tmp_path, monkeypatch):
    ruta = tmp_path / "facebook_publicados.json"
    ruta.write_text(json.dumps({"videos": {"casox": {"videoId": "9"}}, "lugares": {}}), encoding="utf-8")
    monkeypatch.setattr(fb, "registro_de", lambda canal: ruta)
    g = tmp_path / "g.json"
    g.write_text(json.dumps({"titulo": "Caso X"}), encoding="utf-8")
    subidos = []
    monkeypatch.setattr(fb, "publicar_reel", lambda *a, **k: subidos.append(a) or "nuevo")
    cola = [(tmp_path / "casox.mp4", g)]
    assert fb._subir(fb.pz.Canal("datomatagato"), ("p", "t"), {"videos": {}, "lugares": {}}, cola,
                     "2026-12-01 10:00", "guardado", None) is True
    assert subidos == [] and cola == []
