"""Canal "papasia" (12/11/2026): información útil para papás y mamás primerizos.

Una preocupación real de las primeras semanas ("¿por qué llora a la misma hora
cada tarde?", "¿por qué hipa tanto?"), contestada con lo que dicen las
instituciones de salud, en 60-85 segundos y con el mismo video 3D hecho con
código del nicho de tradiciones (illustrated-narrator/tradiciones_3d).

Canal aparte del de Dato Mata Gato: su propio bot de Telegram
(@PapaPRIMEIABOT), su propia voz (Viral C de principal) y sus propios slugs
(`guion-papasia-`). Sale del POC del cólico vespertino, que Javier aprobó el
12/11/2026 (clip_assistance/analisis/nicho_bebes).

ESTO NO ES TRUE CRIME NI TRADICIONES: es salud infantil. Un dato mal puesto le
hace daño a un bebé de verdad y tumba la cuenta. Por eso la revisión de aquí es
la más dura del sistema y rechaza SIN pasar por Claude:

- Dosis de cualquier medicamento, y los medicamentos por su nombre.
- Diagnosticar ("si hace esto, tiene X") o prometer una cura ("esto quita el…").
- Tranquilizar de más ("no te preocupes si…"): este canal dice cuándo SÍ
  preocuparse, que es justo lo que un primerizo no sabe.
- El tema de las vacunas, en cualquier dirección.
- Un "hecho" sin liga a una institución de salud de FUENTES_BUENAS.
- Un video sin el tiempo `cuando_pediatra`: las señales de alarma van SIEMPRE,
  aunque el tema sea inofensivo.

El saber popular no se quita, se atribuye ("te van a decir que son gases") y
enseguida va lo que dicen las guías, igual que en tradiciones.
"""

import json
import re
from pathlib import Path

from dato_mata_gato_bot import canal
from dato_mata_gato_bot import instruccion_tradiciones as _trad

# Los objetos nuevos del canal (illustrated-narrator/tradiciones_3d/src/Objetos.tsx,
# commit fd01699) más los de tradiciones que sirven para este nicho. Si algo no
# está aquí, el render no sabría dibujarlo.
CATALOGO = {
    "Bebe": ("un bebé envuelto en su cobija, de plastilina, con gorrito de osito (alto ~2.1, de "
             "y = -1.05 a 1.05: con escala 1 queda sentado en la nube); es el protagonista del canal",
             {"duerme": "0-1: ojos cerrados y respiración lenta", "llora": "0-1 (0.3 = inquieto; 1 = llanto)",
              "brazos": "0-1: los saca del envoltorio", "feliz": "0-1: sonríe", "salta": "0-1: brinquitos",
              "mira": "-1 a 1: voltea la cabeza", "acostado": "0-1 (acostado mide 2 de ancho: escala 0.6)",
              "brillo": "0-1: se ilumina cuando se habla de él", "cobija": "#hex (azul por defecto)"}),
    # Mecanismos (18/11/2026, tradiciones_3d/src/Mecanismos.tsx): que la escena ACTÚE lo que dice la voz.
    "Mano": ("una mano de adulto (sin cara) que entra por un lado y hace la acción; con escala 1 queda junto a "
             "un Bebe al centro",
             {"gesto": "sostiene|alto|toca|palmadita", "sostiene": "nada|cuchara|biberon",
              "avance": "0-1: entra al cuadro (anímalo)", "lado": "der|izq"}),
    "Corte": ("POR DENTRO, de cerca: una fila de células con carita (pared del intestino, alvéolo, piel), arriba "
              "lo que llega y abajo un vaso de sangre",
              {"tejido": "intestino|alveolo|piel", "poros": "0-1: huecos entre células", "pasan": "0-1: qué "
               "parte de las partículas cruza a la sangre", "particulas": "0-1", "irritado": "0-1",
               "calmado": "0-1", "brillo": "0-1"}),
    "Cuna": ("una cuna de madera con barrotes; el bebé va dentro con posicion [0, -0.2, 0]",
             {"colchon": "0-1 (1 = con colchón; 0 = vacía)", "barrotes": "9",
              "brillo": "0-1", "madera": "#hex"}),
    "Biberon": ("un biberón gordito (alto ~1.75, sentado en la nube); el nivel de leche se anima "
                "para hablar de tomas y cantidades",
                {"nivel": "0-1: cuánta leche tiene (0.6)", "brillo": "0-1",
                 "leche": "#hex", "tapa": "#hex"}),
    # "Por dentro" (17/11/2026, illustrated-narrator/tradiciones_3d/src/Anatomia.tsx):
    # animación médica en plastilina, para enseñar el PORQUÉ de lo que hace el bebé.
    "Panza": ("POR DENTRO: el bebé con el cuerpo transparente: esófago, válvula, estómago con carita, hígado e "
              "intestino (alto ~2; simplificado)",
              {"burbujas": "0-1: aire que sube y sale por la boca (eructo)", "lleno": "0-1: leche en el estómago",
               "regresa": "0-1: leche que sube por el esófago", "abre": "0-1: la válvula", "gases": "0-1: en el intestino",
               "mueve": "0-1: el intestino empuja", "molesto": "0-1: el estómago se queja",
               "resalta": "estomago|esofago|valvula|higado|intestino", "irritado": "0-1", "calmado": "0-1",
               "ondas": "0-1", "silueta": "0-1", "duerme": "0-1", "brillo": "0-1"}),
    "Pulmones": ("POR DENTRO: el bebé transparente: tráquea, pulmones con carita que respiran y el diafragma",
                 {"ritmo": "0-1: qué tan rápido respira", "pausa": "0-1: pausas al dormir",
                  "hipo": "0-1: el diafragma brinca", "duerme": "0-1", "resalta": "pulmones|traquea|diafragma",
                  "irritado": "0-1", "calmado": "0-1", "ondas": "0-1", "silueta": "0-1", "brillo": "0-1"}),
    "Cerebro": ("POR DENTRO: cerebrito con carita y neuronas que se unen",
                {"conexiones": "0-1: neuronas que se conectan (desarrollo)", "duerme": "0-1", "feliz": "0-1",
                 "resalta": "cerebro", "irritado": "0-1", "calmado": "0-1", "ondas": "0-1", "brillo": "0-1"}),
    "Calendario": _trad.CATALOGO["Calendario"],
    "Particulas": _trad.CATALOGO["Particulas"],
    "Sol": _trad.CATALOGO["Sol"],
    # Sin "Piso" (18/11/2026): en plastilina el suelo es la nube y el render lo ignora.
    "Modelo": _trad.CATALOGO["Modelo"],
    "Forma": _trad.CATALOGO["Forma"],
}
COMUNES = _trad.COMUNES
CAMARAS = _trad.CAMARAS
MAX_FORMAS = _trad.MAX_FORMAS
MODELOS_INDICE = _trad.MODELOS_INDICE
# Quien puede protagonizar: el bebé casi siempre, el biberón en los temas de
# alimentación. La cuna no: es el escenario, y un video entero dentro de la cuna
# es lo que dejó al POC sin cambio visual los últimos 35 s (12/11/2026).
PROTAGONISTAS = {"Bebe": "el bebé envuelto", "Biberon": "el biberón (temas de alimentación)"}
# Los objetos "por dentro" y las partes que cada uno puede resaltar (17/11/2026).
# Todo video lleva al menos una escena con alguno: Javier pidió videos más
# descriptivos, con animación médica que enseñe qué pasa dentro del cuerpo.
POR_DENTRO = {"Panza": ("estomago", "esofago", "valvula", "higado", "intestino"),
              "Pulmones": ("pulmones", "traquea", "diafragma"),
              "Cerebro": ("cerebro",),
              "Corte": ()}

# Infografías y momentos (18/11/2026). Javier mandó de referencia un video de
# divulgación donde lo que se ve cambia cada 1-2 s y cada cambio dibuja la frase
# que se dice; el nuestro tenía ~38 de 62 s el mismo bebé dormido. Ahora "desde"
# puede ser la palabra que dispara el cambio (el render la busca en la voz) y
# cada escena puede llevar gráficos: número, barra, anillo, línea, vs y lista.
GRAFICOS = ("numero", "barra", "anillo", "linea", "vs", "lista")
MARCAS = ("ok", "alerta", "no", "info")
ESTADOS = ("bien", "alerta", "calma")
MAX_GRAFICOS = 2
# Un momento amarrado a la voz por cada tantas palabras de la escena (~2.5 s; el
# render rellena con golpes de cámara cada 1.2 s). Con 9, el primer guion real
# (18/11/2026) gastó un turno de corrección solo por una escena de 18 palabras.
PALABRAS_POR_MOMENTO = 10
# Escenas de "solo el bebé" (sin otro objeto ni gráfico) en todo el video.
MAX_SOLO_BEBE = 2
MAX_PASO = 14

# Los 9 tiempos de la fórmula, en orden. `nunca` es el único que puede faltar:
# no todo tema tiene una regla de seguridad dura que valga la pena decir.
TIEMPOS = ("pregunta", "respuesta", "normal", "numeros", "mito", "cuando_pediatra",
           "nunca", "pasa", "cierre")
OPCIONALES = ("nunca", "mito")
RESPALDOS = ("hecho", "saber_popular", "sin_dato")

# De dónde puede salir un "hecho". Sociedades médicas, salud pública y
# universidades: nada de blogs, marcas de fórmula ni "mamás influencers".
FUENTES_BUENAS = (
    "healthychildren.org", "aap.org", "who.int", "paho.org", "cdc.gov", "nhs.uk",
    "nih.gov", "nichd.nih.gov", "medlineplus.gov", "unicef.org", "mayoclinic.org",
    "imss.gob.mx", "gob.mx", "salud.gob.mx", "unam.mx", "insp.mx",
)

# Medido del POC del cólico (12/11/2026): 301 palabras en 80 s, o sea ~235 por
# minuto. La voz de este canal (Viral C) corre bastante más que la de
# tradiciones, así que el rango de allá (180 por minuto) dejaba fuera un video
# que ya funcionaba. 60 a 85 segundos.
MIN_PALABRAS, MAX_PALABRAS = 200, 320
MAX_FRASE = 32
# Una escena de más de esto dura más de ~8 s: necesita que algo se mueva, o se
# vuelve una diapositiva (el defecto del POC del 12/11/2026).
PALABRAS_SIN_MOVIMIENTO = 20
# Cuántas escenas seguidas pueden tener EXACTAMENTE los mismos objetos.
MAX_ESCENAS_IGUALES = 3
# Tradiciones permite 2 etiquetas y 50 letras de subtítulo, pero allá el
# subtítulo es un apunte ("cempōhualli: veinte") y aquí es la institución que
# respalda el dato ("AAP: puede causar ceguera, daño cerebral o la muerte"), que
# no cabe en 50. Medido de las etiquetas del POC, que se leen bien (12/11/2026).
MAX_ETIQUETAS = 3
MAX_SUBTITULO = 70


# --- Lo que no puede decir un video de este canal -------------------------------

_MEDICAMENTOS = re.compile(
    r"\b(paracetamol|acetaminof[eé]n|tempra|ibuprofeno|advil|motrin|aspirina|amoxicilina|"
    r"antibi[oó]tic\w*|simeticona|dimeticona|ranitidina|omeprazol|jarabe|supositorio|"
    r"gotas\s+de|antihistam[ií]nic\w*|melatonina)\b", re.IGNORECASE)
_DOSIS = re.compile(r"\b\d[\d.,]*\s*(mg|ml|mililitros?|miligramos?|gotas?|cucharadit\w+|cucharad\w+)\b",
                    re.IGNORECASE)
_CURA = re.compile(r"\b(cura|curan|curar\w*|quita\s+(el|la|los|las)|elimina\s+(el|la|los|las)|"
                   r"se\s+quita\s+con|acaba\s+con\s+(el|la)|remedio\s+para)\b", re.IGNORECASE)
_DIAGNOSTICO = re.compile(r"(si\s+(tu\s+beb[eé]|lo\s+ves|hace|llora|tiene)[^.?!]{0,60}\b"
                          r"(es|tiene|significa\s+que\s+tiene)\s+(c[oó]lico|reflujo|alergia|infecci[oó]n|"
                          r"intolerancia)\b)", re.IGNORECASE)
_TRANQUILIZAR = re.compile(r"\bno\s+te\s+preocupes\s+si\b", re.IGNORECASE)
_VACUNAS = re.compile(r"\bvacun\w+\b", re.IGNORECASE)
# Lo que tiene que estar.
_ATRIBUIDO = _trad._ATRIBUIDO
_TE_VAN_A_DECIR = re.compile(r"\b(te\s+van\s+a\s+decir|te\s+dir[aá]n|vas\s+a\s+o[ií]r|te\s+van\s+a\s+contar)\b",
                             re.IGNORECASE)
_PEDIATRA = re.compile(r"\b(pediatra|m[eé]dic\w+|doctor\w*|urgencias)\b", re.IGNORECASE)
_NO_SUSTITUYE = re.compile(r"\bno\s+sustituye\b", re.IGNORECASE)
_MANDAR = _trad._MANDAR

PROHIBIDO = (
    (_MEDICAMENTOS, "nombra un medicamento: este canal no habla de medicinas, ni para decir que son "
                    "buenas ni malas. Eso lo receta el pediatra"),
    (_DOSIS, "trae una dosis (mg, ml, gotas, cucharadas): nunca va una cantidad de nada que se le dé "
             "a un bebé"),
    (_CURA, "promete que algo cura o quita: ninguna información de un video cura nada"),
    (_DIAGNOSTICO, "diagnostica ('si hace esto, tiene X'): describe lo que pasa, nunca le pongas "
                   "nombre de enfermedad al bebé de quien te ve"),
    (_TRANQUILIZAR, "dice 'no te preocupes si…': este canal dice cuándo SÍ hay que ir al pediatra, "
                    "que es lo que un primerizo no sabe"),
    (_VACUNAS, "habla de vacunas: el tema no entra en este canal, en ninguna dirección"),
)


def modelos() -> dict[str, str]:
    return _trad.modelos()


def protagonistas() -> dict[str, str]:
    return dict(PROTAGONISTAS)


def _catalogo() -> str:
    lineas = []
    for nombre, (que, props) in CATALOGO.items():
        lineas.append(f"  - {nombre}: {que}. " + ", ".join(f"{k} ({v})" for k, v in props.items()))
    lineas.append("  Todos aceptan además: " + ", ".join(f"{k} ({v})" for k, v in COMUNES.items()))
    por_paquete: dict[str, list[str]] = {}
    for nombre, que in modelos().items():
        por_paquete.setdefault(nombre.split("/")[0], []).append(f"{nombre} ({que})")
    lineas.append("BIBLIOTECA (para Modelo, solo para cosas de fondo):")
    lineas += [f"  {', '.join(v)}" for v in por_paquete.values()]
    return "\n".join(lineas)


INSTRUCCION = r"""
Vas a escribir <<N>> guiones de video corto (60 a 85 segundos) para el canal PAPASIA, de
información útil para papás y mamás PRIMERIZOS.

EL TEMA
<<TEMA>>

DE QUÉ VA
Una preocupación REAL de quien acaba de tener su primer bebé ("¿por qué llora a la misma hora
cada tarde?", "¿por qué se sobresalta dormido?", "¿cuántas veces debería comer?"), contestada
con lo que dicen las instituciones de salud. Quien te ve está cansado, asustado y buscando en
el celular a las tres de la mañana. El video hace dos cosas: le dice qué es normal, y le dice
cuándo SÍ tiene que llamar al pediatra.

ESTO ES SALUD INFANTIL, NO ES UN CANAL DE DATOS CURIOSOS
- NUNCA menciones un medicamento, ni para bien ni para mal. Ninguna dosis, ninguna cantidad de
  nada que se le dé a un bebé. Eso lo receta el pediatra y punto.
- NUNCA diagnostiques ("si hace esto, tiene cólico"): describe lo que pasa, sin ponerle nombre
  de enfermedad al bebé de quien te ve.
- NUNCA prometas que algo cura o quita algo.
- NUNCA digas "no te preocupes si…". Este canal dice cuándo SÍ preocuparse.
- El tema de las vacunas NO entra, en ninguna dirección.
- Si el tema que te tocó no se puede contar sin romper algo de esto, CAMBIA DE TEMA y anótalo.

LOS 9 TIEMPOS (cada escena lleva "tiempo"; en este orden)
- pregunta (0-2 s): la preocupación, en las palabras en que la diría un papá primerizo, con el
  bebé en pantalla desde el cuadro 0. Con signos de pregunta.
- respuesta (3-12 s): la respuesta directa, nombrando a quien lo dice ("la Academia Americana de
  Pediatría le pone horario"). Sin rodeos y sin suspenso.
- normal: lo que casi nadie le dice: que esto le pasa a muchos y no es su culpa. Es la razón por
  la que el video se comparte.
- numeros: el dato que lo vuelve concreto (uno de cada cinco, a las seis semanas, tres horas al
  día). Números en palabras.
- mito (puede faltar): lo que le van a decir los demás, ATRIBUIDO ("te van a decir que son
  gases"), y enseguida lo que dicen las guías. No te burles de quien lo dice.
- cuando_pediatra: OBLIGATORIO EN TODOS LOS VIDEOS, aunque el tema sea inofensivo. Las señales
  concretas con las que hay que llamar al pediatra, tal como las lista la fuente.
- nunca (puede faltar): la regla de seguridad dura del tema, si la hay ("a un bebé nunca se le
  sacude"), con lo que puede pasar y qué hacer en su lugar.
- pasa: cuándo se acaba o qué esperar ("a los tres o cuatro meses se va solo").
- cierre: "esto no sustituye a tu pediatra" (con esas palabras) + "mándaselo a quien…" con una
  persona concreta y reconocible ("a quien hoy anda caminando el pasillo a las ocho de la noche").
De 9 a 12 escenas; de 200 a 320 palabras en total.

LOS DATOS (si no tiene liga de una institución, NO va)
Cada escena lleva "respaldo":
- "hecho": lo dice una de estas instituciones y abriste la página: <<FUENTES>>.
  Va en _schema.fuentes con el id de la escena, con QUÉ dice, QUIÉN lo dice y LA LIGA COMPLETA.
  Sin liga de esos dominios, la revisión lo rechaza.
- "saber_popular": lo que se cree sin evidencia. No se quita: se dice atribuido ("te van a decir
  que…", "dicen que…") y enseguida lo que dicen las guías. También lleva fuente.
- "sin_dato": la pregunta, el cierre, o una frase que solo repite lo ya dicho.
Si una cifra aparece distinta en dos instituciones, usa la más conservadora y anótalo.

LO QUE SE VE (plastilina pastel en 3D + tarjetas de infografía, como un video de divulgación)
Lo que se ve CAMBIA CADA DOS SEGUNDOS y cada cambio dibuja la frase que se está diciendo.
1. AMARRADO A LA VOZ: "desde" (y "hasta") puede ser la PALABRA de esa escena que dispara el cambio,
   tal cual la dice la voz: {"de": 0, "a": 1, "desde": "burbujas"}. Vale en props, etiquetas, gráficos
   y renglones. Un momento así por cada diez palabras de la escena, como mínimo, cada uno en una
   palabra distinta (una escena de veinte palabras lleva dos).
2. LITERAL: "uno de cada cinco" = cinco bebés y uno se ilumina; "si le das una probadita" = la Mano
   acerca la cuchara; "se sella" = el Corte cierra los poros; "se mueven" = el bebé brinca.
3. GRÁFICOS ("graficos", hasta 2 por escena; tarjetas encima del 3D):
   {"tipo": "numero", "valor": 10, "unidad": "segundos", "titulo": "...", "desde": "diez"}
   {"tipo": "barra" o "anillo", "valor": 80, "unidad": "%", "estado": "bien|alerta|calma", "titulo": "...", "desde": "..."}
   {"tipo": "linea", "titulo": "...", "valores": [8 a 40 números: el patrón que describe la fuente], "marcas": [{"i": 12, "texto": "pausa"}], "dibuja": segundos}
   {"tipo": "vs", "izq": {"titulo": "...", "texto": "...", "marca": "ok|alerta|no|info", "desde": "..."}, "der": {...}}
   {"tipo": "lista", "titulo": "Llama si…", "items": [{"texto": "Piel azulada", "marca": "alerta", "desde": "azulada"}]}
   Un número en pantalla lo dice la voz en esa escena y está en la fuente; si no hay cifra, usa vs o
   lista. "numeros" lleva numero, barra, anillo o linea; "cuando_pediatra", una lista con cada señal
   entrando cuando la voz la dice.
4. PESTAÑAS: "paso" (14 letras o menos) es la pestaña de arriba. En TODO el video van de 2 a 4
   nombres distintos, y cada uno se repite en las escenas de esa parte ("La razón" en respuesta y
   normal; "Alarma" en cuando_pediatra y nunca). La pregunta y el cierre pueden ir sin paso.
5. NO SE REPITA LA MISMA ESTAMPA: no más de tres escenas seguidas con los mismos objetos y no más de
   dos escenas de "solo el bebé" (sin otro objeto ni gráfico) en todo el video.
6. Caras: el bebé es estilo juguete. No salen personas: a lo más una Mano, sin cara.
7. Etiquetas: máximo tres por escena, de 34 letras o menos; el subtítulo (70 o menos) es donde va
   la institución que lo dice ("Academia Americana de Pediatría").
8. POR DENTRO (OBLIGATORIO, al menos una escena): con Panza, Pulmones, Cerebro o Corte, enseña qué
   pasa DENTRO del cuerpo cuando el bebé come, eructa, puja, llora, duerme o hipa, mientras la voz
   explica el mecanismo. Va en respuesta, normal o numeros, con respaldo "hecho": no se ilustra nada
   que la fuente no diga. "resalta" la parte de la que se habla; "ondas", causa y efecto;
   "irritado"/"calmado", el antes y el después.
   Ej.: {"objeto": "Panza", "lleno": 0.7, "burbujas": {"de": 0, "a": 1, "desde": "aire"}, "resalta": "estomago"}
Cada escena:
  "visual": de 1 a 6 objetos del CATÁLOGO, cada uno {"objeto": "<nombre>", <props>}.
  "camara": una de estas: <<CAMARAS>>
     o libre: {"pos": [x, y, z], "mira": [x, y, z]}, o {"desde": {...}, "hasta": {...}}.
  "etiquetas": [{"titulo": "...", "subtitulo": "...", "desde": "palabra" o 0.2, "hasta": 0.55}]
  "graficos", "paso" (arriba) y "claves": de 2 a 4 palabras SUELTAS de ESA escena, tal cual las dice la voz.
Cualquier prop numérico se puede ANIMAR: {"de": 0, "a": 1, "desde": "palabra" o 0.55, "hasta": 0.85}.

CATÁLOGO (usa SOLO esto)
<<CATALOGO>>
CÓMO SE VE (15/11/2026): plastilina pastel sobre una nube rosa, con fondo claro. El render pone
solo la nube, el fondo y la luz, y vuelve pastel cualquier color que mandes: no uses colores
oscuros. El cuadro es vertical: con la cámara normal solo se ve de x = -1 a x = 1; lo
que pongas más afuera NO sale (un Bebe chico junto al Calendario va en x = 0.6, no en 1.4).
EL PROTAGONISTA: <<PROTAGONISTAS>>. Va en "protagonista" ({"objeto": "Bebe"}), sale en la
primera escena y en alguna de las tres últimas.

CÓMO SUENA (español de México; de tú; como se lo explicas a tu hermana que acaba de ser mamá)
- Cálido y directo, nunca alarmista y nunca condescendiente. Ninguna frase pasa de 25 palabras.
- Números en palabras. Nada de España ni giros de traducción.
- No le digas a quien te ve lo que "debería" estar haciendo: dile lo que dicen las guías.
- Las preguntas a quien ve son de sí o no.

FORMATO DE CADA GUION
Escríbelo en C:\Android_in\<slug>\guion.json, con slug "guion-papasia-" + palabras cortas del
tema (minúsculas y guiones):
{"formato": "papasia",
 "titulo": "la pregunta, como título",
 "objeto": "de qué trata, en palabras",
 "protagonista": {"objeto": "Bebe"},
 "voz_narrador": "viral_c",
 "descripcion": "2 o 3 frases con lo que un primerizo buscaría, qué instituciones se citan, y al final: Esto no sustituye a tu pediatra.",
 "hashtags": ["4 o 5: #PapasPrimerizos, el tema, #Bebes, #Maternidad o #Paternidad; sin #fyp ni #viral"],
 "plus": {"portada": {"texto": "3 A 5 PALABRAS EN MAYÚSCULAS", "resalta": "1 o 2 de ellas"}},
 "escenas": [ ... ],
 "_schema": {"fuentes": {"<id de escena>": "qué dice, quién lo dice y la liga completa"},
             "descartado": ["lo que no pusiste por las reglas de arriba, y por qué"]}}

AL TERMINAR responde SOLO este bloque JSON:
{"guiones": [{"slug": "...", "titulo": "...", "resumen_hechos": "2 líneas: el dato principal y su institución"}]}
""".strip()

BUSCAR_TEMA = r"""
No te dieron tema: escoge <<CUANTOS>> preocupaciones de las primeras doce semanas que un papá
primerizo busque de madrugada y que una institución de salud conteste claro (el llanto, el
sueño, las tomas, el hipo, los sobresaltos, la popó, el peso, la costra láctea, el ombligo).
Que se pueda mostrar con un bebé, una cuna, un biberón, un calendario y POR DENTRO (la pancita, los
pulmones o el cerebro del bebé).
""".strip()


def instruccion(n: int, tema: str | None, ya_hechos: str, ligera: bool = False) -> str:
    """El prompt del lote. Sin `tema`, Claude escoge."""
    from dato_mata_gato_bot import instruccion_cercania

    if tema:
        descripcion = (f"{tema}. Si te piden más de un guion, cada uno es una preocupación distinta "
                       "sobre este tema, con su propia pregunta.")
    else:
        descripcion = BUSCAR_TEMA.replace("<<CUANTOS>>", str(n))
    texto = (INSTRUCCION.replace("<<N>>", str(n)).replace("<<TEMA>>", descripcion)
             .replace("<<CATALOGO>>", _catalogo())
             .replace("<<FUENTES>>", ", ".join(FUENTES_BUENAS))
             .replace("<<PROTAGONISTAS>>", "; ".join(f"{k} ({v})" for k, v in PROTAGONISTAS.items()))
             .replace("<<CAMARAS>>", "; ".join(f"{k} ({v})" for k, v in CAMARAS.items())))
    if ligera:
        trabajar = (_trad.COMO_TRABAJAR.replace("<<H>>", instruccion_cercania.HERRAMIENTAS)
                    .replace("<<B>>", instruccion_cercania.BUSCAR)
                    .replace("revisar <slug>", "revisar <slug>"))
        texto = texto.replace("\nAL TERMINAR responde", "\n" + trabajar + "\n\nAL TERMINAR responde")
    # Los guiones del canal van en su carpeta, no en la raíz de Dato Mata Gato.
    texto = texto.replace("C:\\Android_in\\<slug>", str(canal.entrada("papasia")) + "\\<slug>")
    return texto + "\n\nYA ESTÁN HECHOS -- no repitas ninguno: " + ya_hechos


# --- Revisión sin Claude --------------------------------------------------------

_vacio = _trad._vacio
_es_num = _trad._es_num
_camara_ok = _trad._camara_ok


def _valor_ok(v) -> bool:
    """El de tradiciones, pero "desde"/"hasta" también pueden ser una palabra de la
    voz (18/11/2026); que la voz la diga lo revisa problemas_de_escena."""
    if isinstance(v, dict) and any(isinstance(v.get(k), str) for k in ("desde", "hasta")):
        v = {k: x for k, x in v.items() if not (k in ("desde", "hasta") and isinstance(x, str))}
    return _trad._valor_ok(v)


def _palabras(texto) -> list[str]:
    return [n for n in (_trad._norma(w) for w in str(texto).split()) if n]


def _dice(frase, texto) -> bool:
    """Si la voz dice `frase` (palabras seguidas) en `texto`."""
    buscadas, dichas = _palabras(frase), _palabras(texto)
    n = len(buscadas)
    return bool(n) and any(dichas[k:k + n] == buscadas for k in range(len(dichas) - n + 1))


def _anclas(x, llave: str = "") -> list[tuple[str, str]]:
    """Las palabras a las que algo está amarrado: los "desde"/"hasta" de texto,
    con su llave."""
    out = []
    if isinstance(x, list):
        for v in x:
            out += _anclas(v)
    elif isinstance(x, dict):
        for k, v in x.items():
            if k in ("desde", "hasta") and isinstance(v, str):
                out.append((k, v))
            else:
                out += _anclas(v, k)
    return out


_UNIDADES = ("cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince "
             "dieciséis diecisiete dieciocho diecinueve veinte veintiuno veintidós veintitrés veinticuatro "
             "veinticinco veintiséis veintisiete veintiocho veintinueve").split()
_DECENAS = {3: "treinta", 4: "cuarenta", 5: "cincuenta", 6: "sesenta", 7: "setenta", 8: "ochenta", 9: "noventa"}


def _en_palabras(n: int) -> list[str]:
    """Cómo puede decir la voz un número de 0 a 100."""
    if 0 <= n < 30:
        extra = {1: ["un", "una"], 21: ["veintiún", "veintiuna"]}.get(n, [])
        return [_UNIDADES[n], *extra]
    if n == 100:
        return ["cien", "ciento"]
    if 30 <= n < 100:
        d, u = divmod(n, 10)
        if not u:
            return [_DECENAS[d]]
        return [f"{_DECENAS[d]} y {w}" for w in ([_UNIDADES[u]] + (["un", "una"] if u == 1 else []))]
    return []


def _voz_dice_numero(valor, texto: str) -> bool:
    if f"{valor:g}" in str(texto):
        return True
    return float(valor).is_integer() and any(_dice(p, texto) for p in _en_palabras(int(valor)))


def problemas_de_graficos(e: dict) -> list[str]:
    """Las tarjetas de infografía de una escena (18/11/2026)."""
    eid, texto = e.get("id", "?"), str(e.get("texto", ""))
    graficos = e.get("graficos")
    if graficos is None:
        return []
    if not isinstance(graficos, list):
        return [f'{eid}: "graficos" es una lista']
    out = []
    if len(graficos) > MAX_GRAFICOS:
        out.append(f"{eid}: máximo {MAX_GRAFICOS} gráficos por escena")
    for g in graficos:
        tipo = g.get("tipo") if isinstance(g, dict) else None
        if tipo not in GRAFICOS:
            out.append(f'{eid}: el gráfico "{tipo}" no existe (hay: {", ".join(GRAFICOS)})')
            continue
        if len(str(g.get("titulo") or "")) > 24:
            out.append(f'{eid}: el título del gráfico "{g.get("titulo")}" pasa de 24 letras')
        if "estado" in g and g["estado"] not in ESTADOS:
            out.append(f'{eid}: "estado" va {", ".join(ESTADOS)}')
        if tipo in ("numero", "barra", "anillo"):
            valor = g.get("valor")
            if not _es_num(valor):
                out.append(f'{eid}: el gráfico {tipo} necesita "valor" (un número)')
            elif not _voz_dice_numero(valor, texto):
                out.append(f"{eid}: el gráfico {tipo} enseña {valor:g} y la voz no lo dice en esta escena: un "
                           "número en pantalla lo tiene que decir la voz (y estar en la fuente); si no hay "
                           "cifra, usa vs o lista")
            elif tipo != "numero" and valor > (g.get("max") or 100):
                out.append(f"{eid}: el {tipo} pasa de su máximo ({g.get('max') or 100})")
        elif tipo == "linea":
            valores = g.get("valores")
            if not (isinstance(valores, list) and 8 <= len(valores) <= 40 and all(_es_num(v) for v in valores)):
                out.append(f'{eid}: la línea lleva "valores": de 8 a 40 números (el patrón que describe la fuente)')
                valores = []
            for m in g.get("marcas") or []:
                if not (isinstance(m, dict) and isinstance(m.get("i"), int) and 0 <= m["i"] < len(valores)
                        and 0 < len(str(m.get("texto") or "")) <= 16):
                    out.append(f'{eid}: cada marca de la línea es {{"i": <posición en valores>, "texto": "16 letras o menos"}}')
        elif tipo == "vs":
            for lado in ("izq", "der"):
                x = g.get(lado)
                if not (isinstance(x, dict) and 0 < len(str(x.get("titulo") or "")) <= 18):
                    out.append(f'{eid}: el vs necesita "{lado}": {{"titulo": "18 letras o menos", ...}}')
                    continue
                if len(str(x.get("texto") or "")) > 34:
                    out.append(f'{eid}: el texto de "{x["titulo"]}" pasa de 34 letras')
                if "marca" in x and x["marca"] not in MARCAS:
                    out.append(f'{eid}: "marca" va {", ".join(MARCAS)}')
        elif tipo == "lista":
            items = g.get("items")
            if not (isinstance(items, list) and 2 <= len(items) <= 5):
                out.append(f'{eid}: la lista lleva de 2 a 5 "items"')
                items = []
            for it in items:
                if not (isinstance(it, dict) and 0 < len(str(it.get("texto") or "")) <= 24):
                    out.append(f'{eid}: cada renglón de la lista es {{"texto": "24 letras o menos", "desde": "palabra"}}')
                elif "marca" in it and it["marca"] not in MARCAS:
                    out.append(f'{eid}: "marca" va {", ".join(MARCAS)}')
    return out


def _tiene_liga_buena(fuente: str) -> bool:
    """Una fuente sirve si trae una liga de FUENTES_BUENAS."""
    ligas = re.findall(r"https?://[^\s,;)]+", str(fuente or ""))
    return any(any(d in liga.lower() for d in FUENTES_BUENAS) for liga in ligas)


def _animado(v) -> bool:
    """Si algún prop del objeto cambia dentro de la escena."""
    return isinstance(v, dict) and any(isinstance(x, dict) and "de" in x and "a" in x for x in v.values())


def _firma(e: dict) -> tuple:
    """Qué objetos tiene una escena, para detectar la estampa repetida."""
    return tuple(sorted(str(v.get("objeto")) for v in e.get("visual") or [] if isinstance(v, dict)))


def problemas_de_escena(e: dict) -> list[str]:
    """Lo mismo que revisa tradiciones (objetos, props, cámara, etiquetas, claves)
    pero contra el catálogo de este canal, más la regla del movimiento."""
    out = []
    eid = e.get("id", "?")
    visual = e.get("visual")
    if not isinstance(visual, list) or not 1 <= len(visual) <= 6:
        out.append(f'{eid}: "visual" lleva de 1 a 6 objetos del catálogo')
        visual = visual if isinstance(visual, list) else []
    for v in visual:
        nombre = v.get("objeto") if isinstance(v, dict) else None
        if nombre not in CATALOGO:
            out.append(f'{eid}: el objeto "{nombre}" no existe en este canal '
                       f'(hay: {", ".join(CATALOGO)})')
            continue
        validos = set(CATALOGO[nombre][1]) | set(COMUNES) | {"objeto"}
        if malos := sorted(set(v) - validos):
            out.append(f'{eid}: {nombre} no tiene {", ".join(malos)} (tiene: '
                       f'{", ".join(sorted(validos - {"objeto"}))})')
        if nombre == "Modelo" and v.get("modelo") not in modelos():
            out.append(f'{eid}: el modelo "{v.get("modelo")}" no está en la biblioteca')
        if nombre in POR_DENTRO and "resalta" in v and v["resalta"] not in POR_DENTRO[nombre]:
            out.append(f'{eid}: {nombre}.resalta no puede ser "{v["resalta"]}" (puede ser: '
                       f'{", ".join(POR_DENTRO[nombre])})')
        for k, x in v.items():
            if not _valor_ok(x):
                out.append(f'{eid}: {nombre}.{k} está mal animado: {{"de": 0, "a": 1, "desde": 0.2, '
                           '"hasta": 0.6}, con desde/hasta entre 0 y 1')
    if sum(isinstance(v, dict) and v.get("objeto") == "Forma" for v in visual) > MAX_FORMAS:
        out.append(f"{eid}: más de {MAX_FORMAS} Forma: con primitivas sueltas se ve como figuras geométricas")
    if not _camara_ok(e.get("camara")):
        out.append(f'{eid}: "camara" tiene que ser una de {", ".join(CAMARAS)} o {{"pos": [x, y, z], '
                   '"mira": [x, y, z]}')
    etiquetas = e.get("etiquetas") or []
    if len(etiquetas) > MAX_ETIQUETAS:
        out.append(f"{eid}: máximo {MAX_ETIQUETAS} etiquetas por escena")
    for et in etiquetas:
        if _vacio(et.get("titulo")) or len(str(et.get("titulo"))) > 34:
            out.append(f'{eid}: la etiqueta "{et.get("titulo")}" va de 1 a 34 letras')
        if len(str(et.get("subtitulo") or "")) > MAX_SUBTITULO:
            out.append(f'{eid}: el subtítulo de "{et.get("titulo")}" pasa de {MAX_SUBTITULO} letras')
        desde, hasta = et.get("desde"), et.get("hasta")
        if isinstance(desde, str):  # amarrada a una palabra: "hasta" es opcional (18/11/2026)
            ok = hasta is None or isinstance(hasta, str) or (_es_num(hasta) and 0 < hasta <= 1)
        else:
            ok = _es_num(desde) and _es_num(hasta) and 0 <= desde < hasta <= 1
        if not ok:
            out.append(f'{eid}: la etiqueta "{et.get("titulo")}" necesita "desde" (una palabra de la voz, o un '
                       "número entre 0 y 1) y \"hasta\" mayor, hasta 1")
    out += problemas_de_graficos(e)
    texto = str(e.get("texto", ""))
    if "paso" in e and not (isinstance(e["paso"], str) and 0 < len(e["paso"]) <= MAX_PASO):
        out.append(f'{eid}: "paso" es el nombre de la pestaña, de 1 a {MAX_PASO} letras')
    # Amarrado a la voz (18/11/2026): la palabra tiene que decirla la voz en ESTA escena.
    anclas = _anclas({k: v for k, v in e.items() if k not in ("texto", "claves", "camara")})
    if fuera := sorted({a for _, a in anclas if not _dice(a, texto)}):
        out.append(f'{eid}: "desde"/"hasta" amarrados a palabras que la voz no dice en esta escena: '
                   f'{", ".join(fuera)} (tal cual el texto, palabras seguidas)')
    # El defecto que Javier vio el 18/11/2026: el mismo bebé quieto mientras la voz
    # explica. Un cambio amarrado a la voz cada ~9 palabras (~2 s).
    palabras = len(texto.split())
    momentos = {" ".join(_palabras(a)) for k, a in anclas if k == "desde"}
    if len(momentos) < (falta := palabras // PALABRAS_POR_MOMENTO):
        out.append(f"{eid}: son {palabras} palabras y lleva {len(momentos)} momentos amarrados a la voz; van al "
                   f"menos {falta} (uno cada {PALABRAS_POR_MOMENTO} palabras): pon \"desde\": \"<palabra>\" en "
                   "props animados, etiquetas, gráficos o renglones, cada uno en una palabra distinta")
    dichas = {_trad._norma(w) for w in str(e.get("texto", "")).split()}
    claves = e.get("claves") or []
    if not claves:
        out.append(f'{eid}: faltan "claves" (2 a 4 palabras de la escena que se resaltan)')
    if fuera := [c for c in claves if _trad._norma(str(c)) not in dichas]:
        out.append(f'{eid}: las claves {", ".join(map(str, fuera))} no son palabras que diga la voz en '
                   "esta escena")
    return out


def problemas_de_seguridad(guion: dict) -> list[str]:
    """Lo que no puede decir un video de salud infantil. Esto no escala a Claude:
    si algo de aquí salta, el guion se tira."""
    out = []
    for e in guion.get("escenas") or []:
        texto = str(e.get("texto", ""))
        eid = e.get("id", "?")
        for patron, motivo in PROHIBIDO:
            if m := patron.search(texto):
                out.append(f'{eid}: "{m.group(0)}" — {motivo}')
    return out


def problemas_de_protagonista(guion: dict) -> list[str]:
    prota = guion.get("protagonista")
    nombre = prota.get("objeto") if isinstance(prota, dict) else None
    if nombre not in PROTAGONISTAS:
        return [f'"protagonista" ({json.dumps(prota, ensure_ascii=False)}) tiene que ser '
                f'{" o ".join(PROTAGONISTAS)}']
    escenas = guion.get("escenas") or []
    en = [any(isinstance(v, dict) and v.get("objeto") == nombre for v in e.get("visual") or [])
          for e in escenas]
    out = []
    if en and not en[0]:
        out.append("el protagonista no sale en la primera escena")
    if en and not any(en[-3:]):
        out.append("el protagonista no regresa en las tres últimas escenas")
    return out


def _tipos(e: dict) -> set:
    return {g.get("tipo") for g in e.get("graficos") or [] if isinstance(g, dict)}


def problemas_de_infografia(escenas: list[dict]) -> list[str]:
    """Lo que hace al video "representativo" (18/11/2026, el video de referencia de
    Javier): el dato con su gráfico, las señales de alarma en lista, pestañas
    coherentes y poco "solo el bebé"."""
    out = []
    for e in escenas:
        tipos = _tipos(e)
        if e.get("tiempo") == "numeros" and not tipos & {"numero", "barra", "anillo", "linea"}:
            out.append(f'{e.get("id")}: el tiempo numeros lleva un gráfico con el dato (numero, barra, anillo o '
                       "linea), entrando cuando la voz lo dice")
        if e.get("tiempo") == "cuando_pediatra" and "lista" not in tipos:
            out.append(f'{e.get("id")}: cuando_pediatra lleva una "lista" con cada señal de alarma, cada renglón '
                       'con "desde": la palabra en que la voz la dice')
    solo_bebe = [e.get("id") for e in escenas if not e.get("graficos")
                 and {v.get("objeto") for v in e.get("visual") or [] if isinstance(v, dict)} <= {"Bebe"}]
    if len(solo_bebe) > MAX_SOLO_BEBE:
        out.append(f"van {len(solo_bebe)} escenas de solo el bebé ({', '.join(map(str, solo_bebe))}); máximo "
                   f"{MAX_SOLO_BEBE}: en las demás pon un gráfico, la Mano, lo de por dentro u otro objeto que "
                   "dibuje lo que dice la voz")
    pasos = list(dict.fromkeys(e["paso"] for e in escenas if isinstance(e.get("paso"), str)))
    if pasos and not 2 <= len(pasos) <= 4:
        out.append(f'"paso": van de 2 a 4 pestañas distintas y hay {len(pasos)} ({", ".join(pasos)})')
    return out


def problemas(guion: dict) -> list[str]:
    """Todo lo que el guion necesita para que el video salga y sea seguro."""
    from dato_mata_gato_bot import fabrica

    out = []
    if guion.get("formato") != "papasia":
        out.append('falta "formato": "papasia"')
    for k in ("titulo", "objeto"):
        if _vacio(guion.get(k)):
            out.append(f'falta "{k}"')
    escenas = guion.get("escenas")
    if not isinstance(escenas, list) or not escenas:
        return out + ['faltan las "escenas"']
    out += problemas_de_seguridad(guion)
    if not 9 <= len(escenas) <= 12:
        out.append(f"lleva {len(escenas)} escenas y van de 9 a 12")
    ids = [e.get("id") for e in escenas]
    if len(set(ids)) != len(ids) or any(_vacio(i) for i in ids):
        out.append('cada escena lleva un "id" propio')
    tiempos = [e.get("tiempo") for e in escenas]
    if malos := sorted({str(t) for t in tiempos if t not in TIEMPOS}):
        out.append(f'"tiempo" no reconocido: {", ".join(malos)} (van: {", ".join(TIEMPOS)})')
    if faltan := [t for t in TIEMPOS if t not in tiempos and t not in OPCIONALES]:
        out.append(f"faltan estos tiempos de la fórmula: {', '.join(faltan)}")
    orden = [TIEMPOS.index(t) for t in tiempos if t in TIEMPOS]
    if orden != sorted(orden):
        out.append("los tiempos van en el orden de la fórmula: " + " → ".join(TIEMPOS))
    if "?" not in str(escenas[0].get("texto", "")):
        out.append("la primera escena es la PREGUNTA que se hace un primerizo (con signos de pregunta)")
    # Las dos que hacen seguro al canal.
    pediatra = next((e for e in escenas if e.get("tiempo") == "cuando_pediatra"), None)
    if pediatra is None:
        out.append('falta el tiempo "cuando_pediatra": las señales para llamar al pediatra van en '
                   "TODOS los videos, aunque el tema parezca inofensivo")
    elif not _PEDIATRA.search(str(pediatra.get("texto", ""))):
        out.append(f'{pediatra.get("id")}: el tiempo cuando_pediatra no nombra al pediatra ni a urgencias')
    ultima = str(escenas[-1].get("texto", ""))
    if not _NO_SUSTITUYE.search(ultima):
        out.append('la última escena tiene que decir que esto "no sustituye" a su pediatra')
    if not _MANDAR.search(ultima):
        out.append('la última escena pide mandarlo a alguien en concreto: "Mándaselo a quien…"')
    palabras = sum(len(str(e.get("texto", "")).split()) for e in escenas)
    if not MIN_PALABRAS <= palabras <= MAX_PALABRAS:
        out.append(f"lleva {palabras} palabras y van de {MIN_PALABRAS} a {MAX_PALABRAS} (60 a 85 segundos)")
    out += problemas_de_protagonista(guion)
    # La animación médica (17/11/2026): el porqué, visto por dentro y con fuente.
    dentro = [e for e in escenas
              if any(isinstance(v, dict) and v.get("objeto") in POR_DENTRO for v in e.get("visual") or [])]
    if not dentro:
        out.append("falta la escena POR DENTRO: al menos una escena con " + ", ".join(POR_DENTRO)
                   + " que enseñe qué pasa dentro del cuerpo del bebé mientras la voz lo explica")
    elif not any(e.get("respaldo") == "hecho" for e in dentro):
        out.append("la escena POR DENTRO explica un mecanismo del cuerpo: lleva respaldo \"hecho\" con su "
                   "fuente, no se ilustra nada que la fuente no diga")
    out += problemas_de_infografia(escenas)
    fuentes = (guion.get("_schema") or {}).get("fuentes") or {}
    for e in escenas:
        eid, texto = e.get("id", "?"), str(e.get("texto", ""))
        if _vacio(texto):
            out.append(f'{eid}: escena sin "texto"')
        for frase in re.split(r"(?<=[.?!:;])\s+", texto):
            if len(frase.split()) > MAX_FRASE:
                out.append(f'{eid}: la frase "{frase[:50]}…" pasa de {MAX_FRASE} palabras; pártela')
        resp = e.get("respaldo")
        if resp not in RESPALDOS:
            out.append(f'{eid}: "respaldo" tiene que ser {", ".join(RESPALDOS)}')
        elif resp != "sin_dato":
            fuente = fuentes.get(eid)
            if _vacio(fuente):
                out.append(f'{eid}: es "{resp}" y no tiene fuente en _schema.fuentes["{eid}"]')
            elif not _tiene_liga_buena(fuente):
                out.append(f'{eid}: la fuente no trae liga de una institución de salud. Tiene que salir '
                           f'de: {", ".join(FUENTES_BUENAS[:8])}…')
        if resp == "saber_popular" and not (_ATRIBUIDO.search(texto) or _TE_VAN_A_DECIR.search(texto)):
            out.append(f'{eid}: es saber_popular y la voz lo dice como hecho; atribúyelo '
                       '("te van a decir que…", "dicen que…")')
        out += problemas_de_escena(e)
    # La estampa repetida: lo que dejó al POC sin cambio visual los últimos 35 s.
    seguidas, anterior = 1, None
    for e in escenas:
        f = _firma(e)
        seguidas = seguidas + 1 if f == anterior else 1
        if seguidas > MAX_ESCENAS_IGUALES:
            out.append(f'{e.get("id")}: van {seguidas} escenas seguidas con los mismos objetos '
                       f'({", ".join(f) or "ninguno"}): cambia de objeto o de encuadre, no más de '
                       f"{MAX_ESCENAS_IGUALES} seguidas")
            break
        anterior = f
    portada = (guion.get("plus") or {}).get("portada") or {}
    en_portada = len(str(portada.get("texto", "")).split())
    if en_portada > 5:  # "falta" confundía: el 15/11/2026 traía 6 palabras y se quedó sin corregir
        out.append(f'"plus.portada.texto" lleva {en_portada} palabras y van de 3 a 5')
    elif en_portada < 3:
        out.append('falta "plus.portada": {"texto": "3 A 5 PALABRAS", "resalta": "1 o 2 de ellas"}')
    if len(str(guion.get("descripcion", "")).split()) < 12:
        out.append('falta "descripcion": 2 o 3 frases con lo que un primerizo buscaría')
    etiquetas = [str(h).strip().lower() for h in guion.get("hashtags", []) if str(h).strip()]
    if len([h for h in etiquetas if h not in fabrica.GENERICOS]) < 4:
        out.append("van de 4 a 5 hashtags útiles (#PapasPrimerizos, el tema, #Bebes)")
    planos = [{"id": e.get("id"), "narracion": str(e.get("texto", ""))} for e in escenas]
    return out + fabrica.problemas_de_registro({"planos": planos})


def es_papasia(guion: dict) -> bool:
    return isinstance(guion, dict) and guion.get("formato") == "papasia"


def resumen_visual(guion: dict) -> str:
    """Los objetos y las instituciones del guion, para el aviso de Telegram."""
    usados = sorted({v.get("objeto") for e in guion.get("escenas", []) for v in e.get("visual", [])
                     if isinstance(v, dict)})
    fuentes = (guion.get("_schema") or {}).get("fuentes") or {}
    ligas = {d for f in fuentes.values() for d in FUENTES_BUENAS if d in str(f).lower()}
    return ("3D: " + ", ".join(map(str, usados))
            + (" · fuentes: " + ", ".join(sorted(ligas)) if ligas else " · SIN FUENTES"))
