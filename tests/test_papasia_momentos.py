"""Momentos amarrados a la voz, gráficos y pestañas de papasia (18/11/2026).

Javier mandó de referencia un video de divulgación donde lo que se ve cambia
cada 1-2 s y cada cambio dibuja la frase que se dice; el nuestro tenía ~38 de
62 s el mismo bebé dormido."""

import json
from pathlib import Path

from dato_mata_gato_bot import instruccion_papasia as f

# El guion que se renderizó a mano para ver todo esto (clip_assistance).
PRUEBA = Path(r"C:\clip_assistance\analisis\nicho_bebes\momentos\guion-papasia-prueba-momentos\guion.json")

TEXTO = "Si respira muy rápido o se le pone la piel azulada, llama al pediatra de inmediato."


def _escena(**extra):
    return {"id": "e1", "texto": TEXTO, "camara": "frente", "claves": ["piel", "azulada"], "respaldo": "hecho",
            "visual": [{"objeto": "Bebe", "llora": {"de": 0, "a": 0.4, "desde": "rápido"}}], **extra}


def test_amarrado_a_una_palabra_que_la_voz_dice():
    assert f.problemas_de_escena(_escena()) == []
    malo = _escena(visual=[{"objeto": "Bebe", "llora": {"de": 0, "a": 1, "desde": "fiebre"}}])
    assert any("fiebre" in p and "no dice" in p for p in f.problemas_de_escena(malo))


def test_un_momento_cada_nueve_palabras():
    # 16 palabras: un momento basta; 27 palabras con uno solo, no.
    largo = _escena(texto=TEXTO + " " + TEXTO[:60])
    assert any("momentos amarrados" in p for p in f.problemas_de_escena(largo))
    con_lista = _escena(texto=largo["texto"], graficos=[{"tipo": "lista", "titulo": "Llama si…", "items": [
        {"texto": "Respira muy rápido", "marca": "alerta", "desde": "respira"},
        {"texto": "Piel azulada", "marca": "alerta", "desde": "azulada"}]}])
    assert not any("momentos amarrados" in p for p in f.problemas_de_escena(con_lista))


def test_un_numero_en_pantalla_lo_dice_la_voz():
    dice = _escena(texto="Las pausas duran hasta diez segundos.", claves=["diez", "segundos"],
                   visual=[{"objeto": "Pulmones", "pausa": {"de": 0, "a": 1, "desde": "pausas"}}],
                   graficos=[{"tipo": "numero", "valor": 10, "unidad": "segundos", "desde": "diez"}])
    assert f.problemas_de_escena(dice) == []
    inventa = {**dice, "graficos": [{"tipo": "barra", "valor": 80, "unidad": "%", "desde": "pausas"}]}
    assert any("enseña 80" in p for p in f.problemas_de_escena(inventa))


def test_numeros_en_palabras():
    assert f._voz_dice_numero(35, "uno de cada treinta y cinco bebés")
    assert f._voz_dice_numero(1, "a una de cada cinco")
    assert f._voz_dice_numero(100, "el cien por ciento")
    assert not f._voz_dice_numero(6, "hacia la mitad de su primer año")


def test_forma_de_los_graficos():
    malo = _escena(graficos=[{"tipo": "pastel"}, {"tipo": "lista", "items": [{"texto": "una"}]},
                             {"tipo": "vs", "izq": {"titulo": "A"}}])
    problemas = " | ".join(f.problemas_de_escena(malo))
    assert "pastel" in problemas and "de 2 a 5" in problemas and '"der"' in problemas
    assert "máximo 2 gráficos" in problemas


def test_numeros_y_cuando_pediatra_llevan_su_grafico():
    escenas = [{"id": "n", "tiempo": "numeros", "visual": [{"objeto": "Calendario"}]},
               {"id": "c", "tiempo": "cuando_pediatra", "visual": [{"objeto": "Bebe"}]}]
    problemas = " | ".join(f.problemas_de_infografia(escenas))
    assert "numeros lleva un gráfico" in problemas and 'lleva una "lista"' in problemas


def test_maximo_dos_escenas_de_solo_el_bebe():
    solo = [{"id": str(i), "visual": [{"objeto": "Bebe"}]} for i in range(3)]
    assert any("solo el bebé" in p for p in f.problemas_de_infografia(solo))
    solo[2]["graficos"] = [{"tipo": "lista"}]
    assert not any("solo el bebé" in p for p in f.problemas_de_infografia(solo))


def test_pestanas():
    una = [{"id": "a", "paso": "Sueño", "visual": []}, {"id": "b", "paso": "Sueño", "visual": []}]
    assert any("pestañas" in p for p in f.problemas_de_infografia(una))
    assert any('"paso"' in p for p in f.problemas_de_escena(_escena(paso="Una pestaña demasiado larga")))


def test_el_guion_de_prueba_pasa_la_revision():
    """El guion con el que se vio todo en el render pasa la revisión entera: lo que
    el render sabe dibujar es lo que el bot pide."""
    if not PRUEBA.exists():
        return
    assert f.problemas(json.loads(PRUEBA.read_text(encoding="utf-8"))) == []
