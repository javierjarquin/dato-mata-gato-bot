"""La escena "por dentro" de papasia (17/11/2026): animación médica obligatoria."""

import json
from pathlib import Path

from dato_mata_gato_bot import instruccion_papasia as f

PRUEBA = Path(r"C:\clip_assistance\analisis\nicho_bebes\por_dentro\guion-papasia-prueba-pordentro\guion.json")


def _escena(visual, respaldo="hecho"):
    return {"id": "e1", "texto": "El aire sube del estómago.", "visual": visual, "camara": "frente",
            "claves": ["aire"], "respaldo": respaldo}


def test_los_objetos_por_dentro_estan_en_el_catalogo():
    for nombre in f.POR_DENTRO:
        assert nombre in f.CATALOGO
        # El Corte (18/11/2026) no tiene partes que señalar.
        assert ("resalta" in f.CATALOGO[nombre][1]) == bool(f.POR_DENTRO[nombre])


def test_resalta_tiene_que_ser_una_parte_del_organo():
    malo = f.problemas_de_escena(_escena([{"objeto": "Panza", "resalta": "corazon"}]))
    assert any("resalta" in p for p in malo)
    assert f.problemas_de_escena(_escena([{"objeto": "Panza", "resalta": "estomago", "burbujas": 1}])) == []


def test_sin_escena_por_dentro_no_pasa():
    guion = {"formato": "papasia", "escenas": [_escena([{"objeto": "Bebe"}])]}
    assert any("POR DENTRO" in p for p in f.problemas(guion))


def test_la_escena_por_dentro_necesita_un_hecho():
    guion = {"formato": "papasia", "escenas": [_escena([{"objeto": "Panza"}], respaldo="sin_dato")]}
    assert any("respaldo" in p and "POR DENTRO" in p for p in f.problemas(guion))
    guion = {"formato": "papasia", "escenas": [_escena([{"objeto": "Panza"}])]}
    assert not any("POR DENTRO" in p for p in f.problemas(guion))


def test_el_guion_de_prueba_del_render_usa_props_validos():
    """El guion con el que se vieron los objetos en el render (cuadros.py) pasa
    la revisión de objetos del bot: lo que el render dibuja es lo que el bot pide."""
    if not PRUEBA.exists():
        return
    for e in json.loads(PRUEBA.read_text(encoding="utf-8"))["escenas"]:
        # Ese guion es de antes de los momentos amarrados a la voz (18/11/2026):
        # aquí solo importa que objetos y props existan.
        objetos = [p for p in f.problemas_de_escena({**e, "respaldo": "hecho"})
                   if any(x in p for x in ("no existe", "no tiene", "resalta", "mal animado"))]
        assert objetos == []
