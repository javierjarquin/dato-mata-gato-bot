"""Modo automático de /lotegrande, conversación/perenne y "que envejezca bien" (14/10/2026)."""

import asyncio
import json
from datetime import datetime
from types import SimpleNamespace

from dato_mata_gato_bot import bot, fabrica, instruccion_cercania


def test_mezcla_tres_noticias_por_dos_perennes():
    assert instruccion_cercania.repartir_vigencias(5) == [("conversacion", 3), ("perenne", 2)]
    assert dict(instruccion_cercania.repartir_vigencias(20)) == {"conversacion": 12, "perenne": 8}
    # Compensa lo que ya hay: si sobran noticias, la tanda va a perennes.
    assert dict(instruccion_cercania.repartir_vigencias(2, {"conversacion": 5, "perenne": 0})) == {"perenne": 2}


def test_instruccion_por_vigencia():
    noticia = instruccion_cercania.instruccion("cancun", 3, "-", vigencia="conversacion",
                                               hoy=datetime(2026, 10, 14).date())
    perenne = instruccion_cercania.instruccion("cancun", 2, "-", vigencia="perenne")
    # Desde el 14/10/2026: tema de este mes que hace hablar (antes, noticia de 2 días).
    assert "ESTÁ HABLANDO" in noticia and "14/09/2026" in noticia and "HACE HABLAR" in noticia
    assert "SIGUE PASANDO" in perenne and "ESTÁ HABLANDO" not in perenne
    assert "DOS PREGUNTAS directas" in noticia and "DOS PREGUNTAS directas" in perenne
    for t in (noticia, perenne):
        assert "QUE ENVEJEZCA BIEN" in t and "VALOR PRÁCTICO" in t and "<<" not in t


def _guion(narracion, **schema):
    return {"planos": [{"id": "p00", "narracion": narracion}], "_schema": schema}


def test_tiempo_relativo_en_la_voz():
    out = fabrica.problemas_de_vigencia(_guion("Ayer cerraron la playa y esta semana sigue igual."))
    assert out and "'ayer'" in out[0] and "'esta semana'" in out[0]
    assert fabrica.problemas_de_vigencia(_guion("Esa mañana, en octubre de dos mil veintiséis, cerró.")) == []


def test_noticia_de_mas_de_un_mes_no_pasa():
    hoy = datetime(2026, 10, 14, 9)
    vieja = _guion("x", vigencia="conversacion", impacto="lo más leído de PorEsto",
                   condiciones={"2_esta_pasando_ahorita": "PorEsto, 10/09/2026: cerró."})
    nueva = _guion("x", vigencia="conversacion", impacto="lo más leído de PorEsto",
                   condiciones={"2_esta_pasando_ahorita": "PorEsto, 12/10/2026: cerró."})
    assert any("10/09/2026" in p for p in fabrica.problemas_de_vigencia(vieja, "conversacion", hoy))
    assert fabrica.problemas_de_vigencia(nueva, "conversacion", hoy) == []
    sin_impacto = _guion("x", vigencia="conversacion", condiciones={"2_esta_pasando_ahorita": "13/10/2026"})
    assert any("impacto" in p for p in fabrica.problemas_de_vigencia(sin_impacto, "conversacion", hoy))
    assert any('"perenne"' in p for p in fabrica.problemas_de_vigencia(nueva, "perenne", hoy))


def test_aviso_de_limite_semanal():
    ahora = datetime(2026, 10, 14, 6, 0)  # martes
    assert fabrica.hora_de_reset("weekly limit · resets Oct 20, 3pm", ahora) == datetime(2026, 10, 20, 15, 2)
    assert fabrica.hora_de_reset("resets Mon 9am", ahora) == datetime(2026, 10, 19, 9, 2)
    assert fabrica.hora_de_reset("session limit · resets 3:40pm", ahora) == datetime(2026, 10, 14, 15, 42)


def test_noticias_primero_en_la_fila():
    estado = {"videos": {"a": {"estado": "pendiente", "intentos": 0, "vigencia": "perenne"},
                         "b": {"estado": "pendiente", "intentos": 0, "vigencia": "conversacion"},
                         "c": {"estado": "pendiente", "intentos": 0, "vigencia": "perenne"}}}
    assert fabrica.pendientes(estado) == ["b", "a", "c"]


def test_tanda_automatica_reparte_vigencias(monkeypatch):
    pedidos = []

    async def falso(avisador, clave, cant, ligera=None, vigencia=None):
        pedidos.append((clave, vigencia, cant))
        return [{"slug": f"guion-{clave}-{vigencia}-{i}"} for i in range(cant)], [f"s-{vigencia}"]

    monkeypatch.setattr(fabrica, "_guiones_de_cercania", falso)
    estado = {"objetivo": 20, "videos": {}, "guiones_pedidos": 0, "formato": "cercania",
              "tema": "cancun", "por_tanda": 6, "vigencias": True}
    nuevos, limite = fabrica.escribir_tanda(estado)
    assert limite is None and len(nuevos) == 6
    # De a dos por sesión de Claude (20/10/2026): las 4 de conversación son 2 + 2.
    assert sorted(pedidos) == [("cancun", "conversacion", 2), ("cancun", "conversacion", 2),
                               ("cancun", "perenne", 2)]
    assert estado["_vigencias"]["guion-cancun-conversacion-0"] == "conversacion"


def test_lotegrande_automatico_crea_la_fabrica(tmp_path, monkeypatch):
    monkeypatch.setattr(fabrica, "RAIZ", tmp_path)
    monkeypatch.setattr(bot, "_authorized", lambda chat: True)
    lanzados = []
    import subprocess
    monkeypatch.setattr(subprocess, "Popen", lambda args, **k: lanzados.append(args))
    respuestas = []

    async def responder(texto, **_):
        respuestas.append(texto)

    update = SimpleNamespace(effective_chat=SimpleNamespace(id=1),
                             message=SimpleNamespace(reply_text=responder))
    asyncio.run(bot.cmd_lotegrande(update, SimpleNamespace(args=["20", "0-9", "cancun"])))
    estados = list(tmp_path.glob("auto-*/estado.json"))
    assert len(estados) == 1
    e = json.loads(estados[0].read_text(encoding="utf-8"))
    assert (e["objetivo"], e["horas_claude"], e["tema"], e["vigencias"]) == (20, "0-9", "cancun", True)
    assert lanzados and lanzados[0][-2:] == ["ciclo", e["lote"]]
    assert "12 conversaciones + 8 perennes" in respuestas[0]

    # Con una activa no se crea otra: comparten la voz.
    asyncio.run(bot.cmd_lotegrande(update, SimpleNamespace(args=["5", "dia", "cercania"])))
    assert len(list(tmp_path.glob("auto-*/estado.json"))) == 1 and "Ya hay una fábrica" in respuestas[-1]

    asyncio.run(bot.cmd_pararfabrica(update, SimpleNamespace(args=[])))
    assert json.loads(estados[0].read_text(encoding="utf-8"))["terminado"] is True


def test_tanda_cortada_no_cuenta_para_la_ventana(monkeypatch):
    monkeypatch.setenv("FABRICA_TANDAS_5H", "1")
    ahora = datetime(2026, 10, 14, 11, 0)
    cortada = {"horas_claude": "", "consumo": [{"t": "2026-10-14T09:13", "guiones": 4, "cortada": True}]}
    assert fabrica.puede_usar_claude(cortada, ahora) is None
    entera = {"horas_claude": "", "consumo": [{"t": "2026-10-14T09:13", "guiones": 6}]}
    assert "ya se pidieron" in fabrica.puede_usar_claude(entera, ahora)



def test_dos_preguntas_directas():
    planos = lambda **n: {"planos": [{"id": k, "narracion": v} for k, v in n.items()]}
    assert fabrica.problemas_de_preguntas(planos(p01="¿A ti ya te cobraron?", p04="¿Tú pagarías?")) == []
    sin_temprana = fabrica.problemas_de_preguntas(planos(p03="Nada.", p04="¿Tú pagarías?"))
    assert len(sin_temprana) == 1 and "segundo diez" in sin_temprana[0]
    sin_mitad = fabrica.problemas_de_preguntas(planos(p02="¿Y tú?, ¿lo sabías?"))
    assert len(sin_mitad) == 1 and "mitad" in sin_mitad[0]


def test_redes_reparte_mayoria_polemica():
    """/lotegrande N dia redes (20/10/2026): 3 polémica : 2 tema viral, sobre lo hecho."""
    # Una de cada cinco es comparativa; el resto 3:2 polémica contra viral.
    assert fabrica.repartir_redes(5) == [("polemica", 2), ("viral", 2), ("comparativa", 1)]
    assert fabrica.repartir_redes(10) == [("polemica", 5), ("viral", 3), ("comparativa", 2)]
    assert fabrica.repartir_redes(1) == [("polemica", 1)]
    assert fabrica.repartir_redes(2, {"polemica": 3, "viral": 0}) == [("viral", 1), ("comparativa", 1)]


def test_tanda_redes_llama_a_las_dos_formulas(monkeypatch):
    pedidos = []

    def falso(formula):
        async def escribir(avisador, tema, cant, ligera=None):
            pedidos.append((formula, cant))
            return [{"slug": f"guion-{formula}-{len(pedidos)}-{i}"} for i in range(cant)], ["s"]
        return escribir

    monkeypatch.setattr(fabrica, "_guiones_de_polemica", falso("polemica"))
    monkeypatch.setattr(fabrica, "_guiones_virales", falso("viral"))
    monkeypatch.setattr(fabrica, "_guiones_comparativa", falso("comparativa"))
    estado = {"objetivo": 20, "videos": {}, "guiones_pedidos": 0, "formato": "redes", "por_tanda": 5}
    nuevos, limite = fabrica.escribir_tanda(estado)
    assert limite is None and len(nuevos) == 5 and estado["guiones_pedidos"] == 5
    assert pedidos == [("polemica", 2), ("viral", 2), ("comparativa", 1)]


def test_lotegrande_con_redes_es_redes(tmp_path, monkeypatch):
    """20/10/2026: Javier mandó "/lotegrande 10" y le salió el lote viejo. Desde el
    06/11 el default es "todos"; las redes van con "redes"."""
    monkeypatch.setattr(fabrica, "RAIZ", tmp_path)
    monkeypatch.setattr(bot, "_authorized", lambda chat: True)
    import subprocess
    monkeypatch.setattr(subprocess, "Popen", lambda args, **k: None)
    respuestas = []

    async def responder(texto, **_):
        respuestas.append(texto)

    update = SimpleNamespace(effective_chat=SimpleNamespace(id=1),
                             message=SimpleNamespace(reply_text=responder))
    asyncio.run(bot.cmd_lotegrande(update, SimpleNamespace(args=["10", "redes"])))
    e = json.loads(next(tmp_path.glob("redes-*/estado.json")).read_text(encoding="utf-8"))
    assert (e["formato"], e["objetivo"], e["horas_claude"]) == ("redes", 10, "")
    assert "5 polémica + 3 tema viral + 2 comparativa" in respuestas[0]


def test_lotegrande_con_dias_programa_la_publicacion(tmp_path, monkeypatch):
    """22/11/2026, Javier: "/lotegrande 10 3 significa 10 videos entre 3 días"."""
    monkeypatch.setattr(fabrica, "RAIZ", tmp_path)
    monkeypatch.setattr(bot, "_authorized", lambda chat: True)
    import subprocess
    monkeypatch.setattr(subprocess, "Popen", lambda args, **k: None)
    publicaciones = []
    monkeypatch.setattr(bot, "_lanzar_publicacion", lambda u, lote, n, dias: publicaciones.append((lote, n, dias)))
    respuestas = []

    async def responder(texto, **_):
        respuestas.append(texto)

    update = SimpleNamespace(effective_chat=SimpleNamespace(id=1),
                             message=SimpleNamespace(reply_text=responder))
    asyncio.run(bot.cmd_lotegrande(update, SimpleNamespace(args=["10", "3"])))
    e = json.loads(next(tmp_path.glob("redes-*/estado.json")).read_text(encoding="utf-8"))
    assert e["objetivo"] == 10  # antes el 3 pisaba al 10
    assert publicaciones == [(e["lote"], 10, 3)]
    assert "se sube a TikTok" in respuestas[0]

    # Sin días, como siempre: no se toca Zernio. Más días que videos, no.
    asyncio.run(bot.cmd_pararfabrica(update, SimpleNamespace(args=[])))
    asyncio.run(bot.cmd_lotegrande(update, SimpleNamespace(args=["3", "5"])))
    assert respuestas[-1].startswith("Uso:") and len(publicaciones) == 1


def test_lotegrande_con_todos_es_uno_de_cada_formato(tmp_path, monkeypatch):
    """06/11/2026, Javier: "el lote grande tiene que generar cualquiera de los
    formatos que tenemos, no solo de noticias... si te pido 5 es uno de cada formato".
    Desde el 29/11/2026 eso va con "todos"; el default volvió a redes."""
    monkeypatch.setattr(fabrica, "RAIZ", tmp_path)
    monkeypatch.setattr(bot, "_authorized", lambda chat: True)
    import subprocess
    monkeypatch.setattr(subprocess, "Popen", lambda args, **k: None)
    respuestas = []

    async def responder(texto, **_):
        respuestas.append(texto)

    update = SimpleNamespace(effective_chat=SimpleNamespace(id=1),
                             message=SimpleNamespace(reply_text=responder))
    asyncio.run(bot.cmd_lotegrande(update, SimpleNamespace(args=["5", "todos"])))
    e = json.loads(next(tmp_path.glob("todos-*/estado.json")).read_text(encoding="utf-8"))
    assert (e["formato"], e["objetivo"]) == ("todos", 5)
    assert "×" not in respuestas[0] and "lo que no te dicen" in respuestas[0]


def test_lotegrande_solo_con_cantidad_es_redes(tmp_path, monkeypatch):
    """29/11/2026, Javier: "el actual no es tan viral, mejor regresemos al que sí funciona"."""
    monkeypatch.setattr(fabrica, "RAIZ", tmp_path)
    monkeypatch.setattr(bot, "_authorized", lambda chat: True)
    import subprocess
    monkeypatch.setattr(subprocess, "Popen", lambda args, **k: None)
    respuestas = []

    async def responder(texto, **_):
        respuestas.append(texto)

    update = SimpleNamespace(effective_chat=SimpleNamespace(id=1),
                             message=SimpleNamespace(reply_text=responder))
    asyncio.run(bot.cmd_lotegrande(update, SimpleNamespace(args=["10"])))
    e = json.loads(next(tmp_path.glob("redes-*/estado.json")).read_text(encoding="utf-8"))
    assert (e["formato"], e["objetivo"]) == ("redes", 10)
    assert "Cancún" in respuestas[0]


def _falsas(monkeypatch, sin_guion=(), sin_temas=()):
    pedidos = []

    def falso(formula):
        async def escribir(avisador, tema, cant, ligera=None, vigencia=None):
            pedidos.append((formula, tema, cant))
            if formula in sin_temas:
                raise fabrica.expediente.SinTemasFrescos("nada de los últimos 3 días")
            if formula in sin_guion:
                return [], ["s"]  # hubo temas, Claude los rechazó todos
            return [{"slug": f"guion-{formula}-{len(pedidos)}-{i}"} for i in range(cant)], ["s"]
        return escribir

    for nombre, formula in [("_guiones_de_polemica", "polemica"), ("_guiones_virales", "viral"),
                            ("_guiones_comparativa", "comparativa"), ("_guiones_de_cercania", "cercania")]:
        monkeypatch.setattr(fabrica, nombre, falso(formula))
    monkeypatch.setattr(fabrica, "telegram", lambda *a, **k: None)
    return pedidos


def test_redes_sin_guion_de_polemica_se_llena_con_cancun_y_no_insiste(monkeypatch):
    """29/11/2026: la polémica salía en cero ~30 veces seguidas (~300 mil tokens cada una)."""
    from datetime import datetime
    pedidos = _falsas(monkeypatch, sin_guion={"polemica"})
    estado = {"objetivo": 20, "videos": {}, "guiones_pedidos": 0, "formato": "redes", "por_tanda": 5,
              "lote": "redes-x"}
    nuevos, limite = fabrica.escribir_tanda(estado)
    assert limite is None and len(nuevos) == 3 + 2  # viral 2 + comparativa 1 + Cancún 2
    assert ("cercania", "cancun", 2) in pedidos
    assert datetime.fromisoformat(estado["sin_temas_frescos"]["polemica"]) > datetime.now()  # 3 h en total
    pedidos.clear()
    fabrica.escribir_tanda(estado)  # la tanda siguiente ya no pide polémica
    assert not any(f == "polemica" for f, _, _ in pedidos)
    assert any(f == "cercania" for f, _, _ in pedidos)


def test_redes_sin_temas_frescos_tambien_va_a_cancun(monkeypatch):
    pedidos = _falsas(monkeypatch, sin_temas={"polemica", "viral"})
    estado = {"objetivo": 20, "videos": {}, "guiones_pedidos": 0, "formato": "redes", "por_tanda": 5,
              "lote": "redes-x"}
    nuevos, _ = fabrica.escribir_tanda(estado)
    assert [p for p in pedidos if p[0] == "cercania"] and len(nuevos) == 1 + 4  # comparativa + Cancún


def test_un_lote_solo_de_polemica_no_cambia_de_formula(monkeypatch):
    pedidos = _falsas(monkeypatch, sin_guion={"polemica"})
    estado = {"objetivo": 20, "videos": {}, "guiones_pedidos": 0, "formato": "polemica", "por_tanda": 2,
              "lote": "polemica-x"}
    nuevos, _ = fabrica.escribir_tanda(estado)
    assert nuevos == [] and not any(f == "cercania" for f, _, _ in pedidos)
