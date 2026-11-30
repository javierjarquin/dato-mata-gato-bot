"""Publica en la Página de Facebook de cada canal, 2 Reels al día, por la Graph API (gratis).

    python tools/publicar_facebook.py                       # muestra qué toca hoy (no publica)
    python tools/publicar_facebook.py --confirmar           # publica lo que ya toca (lo corre la tarea)
    python tools/publicar_facebook.py --canal papasia --ya --confirmar   # adelanta el siguiente lugar de hoy
    python tools/publicar_facebook.py token <TOKEN_DE_USUARIO>          # configura las dos páginas
    python tools/publicar_facebook.py --canal papasia token <TOKEN> --pagina "Papás"   # solo una
    python tools/publicar_facebook.py metricas                           # reproducciones, % visto, por hora
    python tools/publicar_facebook.py instalar | desinstalar

TikTok va por Zernio (programar_zernio.py); Facebook, aparte y con su propio
ritmo (Javier, 29/11/2026): 2 al día en cada canal, de TODOS los videos
archivados en <canal>\\lotes que no han salido en Facebook.
  13:00  el más NUEVO sin publicar   (el canal se ve al día)
  19:00  el más VIEJO sin publicar   (se vacía lo guardado: con el tiempo salen todos)
Hora de México. Un lugar de hoy que ya pasó se publica en la siguiente vuelta;
los de días anteriores no se reponen (nada de ráfagas si la PC estuvo apagada).
Uno por vuelta y por canal.

Cada canal lee FACEBOOK_PAGE_ID y FACEBOOK_PAGE_TOKEN solo de SU .env (.env o
.env.papasia): un canal nunca publica en la página del otro. Sin esas dos, el
canal se salta. El token de página sacado de un token de usuario de larga
duración no vence (solo si cambia la contraseña, se quita la app o se deja de
ser admin); el subcomando `token` lo saca y lo guarda.

Reel = start -> subir el archivo a rupload.facebook.com -> finish(PUBLISHED),
con la etiqueta de IA de Meta (is_ai_generated).

Texto para Facebook (29/11/2026), no copia del de TikTok: en Facebook el
alcance lo mueven los comentarios y que lo compartan, y los hashtags pesan
poco. Abre con el gancho del guion + título, sigue la descripción, cierra con
una pregunta a quien ve (de las que dice la voz; si no hay, una del canal) y
lleva máximo 3 hashtags. Papasia siempre cierra con "no sustituye a tu pediatra".
Primer comentario de la página: las fuentes del guion (las ligas), una vez que
el Reel ya existe; si falla, se reintenta en las siguientes vueltas.

Métricas: una vez al día (después de las 23:00) se guarda
<canal>\facebook_metricas.csv con reproducciones, alcance, segundos vistos,
% visto, reacciones y comentarios de cada Reel, con su hora y su tipo de lote,
para decidir horas y formatos con datos. Las reproducciones y el tiempo visto
piden el permiso read_insights en el token.

Registro por canal: <canal>\\facebook_publicados.json. Aviso por Telegram (el
bot de cada canal) al publicar y si algo falla. Corre en su propia tarea de
Windows cada 15 min ("DatoMataGato Facebook"), aparte de la fábrica, para que
un render largo no atrase la hora.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from dotenv import dotenv_values

sys.path.insert(0, str(Path(__file__).resolve().parent))
import programar_zernio as pz  # noqa: E402  (canales, videos archivados, texto del post)

VERSION = "v23.0"
GRAPH = f"https://graph.facebook.com/{VERSION}"
RUPLOAD = f"https://rupload.facebook.com/video-upload/{VERSION}"
TAREA = "DatoMataGato Facebook"
LUGARES = [("13:00", "nuevo"), ("19:00", "guardado")]
INTENTOS_MAX = 4          # un lugar que falla 4 vueltas seguidas (~1 h) se da por perdido
RECIEN_ARCHIVADO_S = 300  # un mp4 que se acaba de copiar a lotes puede estar a medias


# ---------- configuración por canal ----------

def env_canal(c: pz.Canal) -> dict:
    return dotenv_values(c.env) if c.env.exists() else {}


def credenciales(c: pz.Canal) -> tuple[str, str] | None:
    v = env_canal(c)
    if v.get("FACEBOOK_PAGE_ID") and v.get("FACEBOOK_PAGE_TOKEN"):
        return v["FACEBOOK_PAGE_ID"], v["FACEBOOK_PAGE_TOKEN"]
    return None


def lugares_de(c: pz.Canal) -> list[tuple[str, str]]:
    """Los horarios del canal: FACEBOOK_HORARIOS en su .env ("10:00 guardado,13:00 nuevo,
    19:00 guardado"; Dato Mata Gato va con 3 al día desde el 29/11/2026). Sin eso, LUGARES."""
    crudo = (env_canal(c).get("FACEBOOK_HORARIOS") or "").strip()
    if not crudo:
        return LUGARES
    out = []
    for parte in crudo.split(","):
        hora, _, tipo = parte.strip().partition(" ")
        tipo = tipo.strip() or "guardado"
        if not re.fullmatch(r"\d{2}:\d{2}", hora) or tipo not in ("nuevo", "guardado"):
            raise ValueError(f"FACEBOOK_HORARIOS mal escrito en {c.env.name}: {parte!r}")
        out.append((hora, tipo))
    return sorted(out)


def filtra(c: pz.Canal) -> bool:
    """FACEBOOK_FILTRAR=0 en el .env del canal: salen TODOS los videos archivados, sin
    los filtros de motivo_para_no_publicar (Javier para Dato Mata Gato, 29/11/2026:
    "pon todos sin importar")."""
    return (env_canal(c).get("FACEBOOK_FILTRAR") or "1").strip() != "0"


def registro_de(c: pz.Canal) -> Path:
    return c.raiz / "facebook_publicados.json"


def telegram(c: pz.Canal, texto: str) -> None:
    """Por el bot del canal: el .env base y, encima, el del canal (como canal.cargar)."""
    v = {**dotenv_values(pz.RAIZ_BOT / ".env"), **env_canal(c)}
    token = v.get("TELEGRAM_BOT_TOKEN")
    chat = (v.get("TELEGRAM_ALLOWED_CHAT_IDS") or "").split(",")[0].strip()
    if not (token and chat):
        return
    datos = urllib.parse.urlencode({"chat_id": chat, "text": texto[:4000],
                                    "disable_web_page_preview": "true"}).encode()
    try:
        urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data=datos, timeout=30)
    except Exception as e:  # noqa: BLE001 -- un aviso nunca tumba la publicación
        print(f"  (Telegram: {e})")


# ---------- Graph API ----------

class ErrorMeta(RuntimeError):
    pass


def graph(metodo: str, url: str, campos: dict | None = None, cuerpo: bytes | None = None,
          cabeceras: dict | None = None, timeout: int = 120) -> dict:
    if metodo == "GET" and campos:
        url += "?" + urllib.parse.urlencode(campos)
    elif campos is not None:
        cuerpo = urllib.parse.urlencode(campos).encode()
    req = urllib.request.Request(url, data=cuerpo, method=metodo, headers=cabeceras or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        texto = e.read().decode("utf-8", "replace")
        try:
            err = json.loads(texto).get("error", {})
            raise ErrorMeta(f"{e.code} {err.get('code')}: {err.get('message')}") from None
        except ValueError:
            raise ErrorMeta(f"{e.code}: {texto[:500]}") from None


def publicar_reel(pagina: str, token: str, video: Path, titulo: str, texto: str,
                  programar: datetime | None = None) -> str:
    """Sube el Reel y lo publica ya, o lo deja programado en Facebook para `programar`
    (hora de México, sin zona)."""
    base = f"{GRAPH}/{pagina}/video_reels"
    vid = graph("POST", base, {"upload_phase": "start", "access_token": token})["video_id"]
    for intento in range(3):  # 29/11/2026: un corte de SSL a media subida tumbaba la vuelta
        try:
            subida = graph("POST", f"{RUPLOAD}/{vid}", cuerpo=video.read_bytes(), timeout=900, cabeceras={
                "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(video.stat().st_size)})
            break
        except OSError:
            if intento == 2:
                raise
            time.sleep(10)
    if not subida.get("success"):
        raise ErrorMeta(f"subida sin éxito: {subida}")
    estado = ({"video_state": "SCHEDULED",
               "scheduled_publish_time": str(int(programar.replace(tzinfo=pz.TZ).timestamp()))}
              if programar else {"video_state": "PUBLISHED"})
    fin = graph("POST", base, {"upload_phase": "finish", "video_id": vid, **estado,
                               "title": titulo, "description": texto, "is_ai_generated": "true",
                               "access_token": token})
    if not fin.get("success"):
        raise ErrorMeta(f"finish sin éxito: {fin}")
    return vid


def titulo_guion(guion: Path) -> str:
    return json.loads(guion.read_text(encoding="utf-8")).get("titulo", "").strip()


# ---------- texto del Reel y primer comentario ----------

A_QUIEN_VE = re.compile(r"\b(tú|tu|tus|te|ti|usted|ustedes|conoces|sabías|has|harías|crees|opinas|cuéntanos|"
                        r"cuéntame|dime)\b", re.I)
PREGUNTA_DEL_CANAL = {
    "datomatagato": "¿Tú qué opinas? Te leo en los comentarios.",
    "papasia": "¿A tu bebé también le pasa? Cuéntanos en los comentarios.",
}
ETIQUETA_DEL_CANAL = {"datomatagato": "#DatoMataGato", "papasia": "#PapasPrimerizos"}
AVISO_PEDIATRA = "Esto no sustituye la consulta con tu pediatra."
MAX_HASHTAGS = 3


def _lo_que_dice_la_voz(d: dict) -> list[str]:
    textos = []
    for p in (d.get("planos") or []) + (d.get("escenas") or []):
        if isinstance(p, dict):
            textos += [str(p[k]) for k in ("narracion", "texto") if isinstance(p.get(k), str)]
    return textos


def pregunta_a_quien_ve(d: dict) -> str | None:
    """Una pregunta de la voz para cerrar el texto (nunca la del título):
    primero una dirigida a quien ve ("¿En tu casa todavía ven sus películas?");
    si no hay, la última de fondo de 4+ palabras ("¿Quién ganó con su muerte?"),
    con la invitación a comentar. Las muletillas ("¿Y sabes qué?") no cuentan."""
    titulo = (d.get("titulo") or "").strip().lower()
    preguntas = [q.strip() for t in _lo_que_dice_la_voz(d) for q in re.findall(r"¿[^¿?]{6,160}\?", t)]
    del_titulo = set(re.findall(r"\w+", titulo))
    preguntas = [q for q in preguntas
                 if len(set(re.findall(r"\w+", q.lower())) & del_titulo) < 0.6 * len(re.findall(r"\w+", q))]
    for q in preguntas:
        if A_QUIEN_VE.search(q):
            return q
    de_fondo = [q for q in preguntas if len(q.split()) >= 4]
    return f"{de_fondo[-1]} Te leo en los comentarios." if de_fondo else None


def texto_facebook(canal: str, d: dict) -> str:
    titulo = (d.get("titulo") or "").strip()
    gancho = d.get("gancho") if isinstance(d.get("gancho"), str) else ""
    gancho = gancho.strip().rstrip(".")
    primera = f"{gancho} · {titulo}" if gancho and gancho.lower() not in titulo.lower() else titulo
    partes = [primera]
    desc = (d.get("descripcion") or "").strip()
    if desc and desc.lower() != titulo.lower():
        partes.append(desc)
    # Cerrar con una pregunta, salvo que la descripción ya le pregunte a quien ve.
    ya_pregunta = any(A_QUIEN_VE.search(q) for q in re.findall(r"¿[^¿?]+\?", desc))
    if not ya_pregunta:
        partes.append(pregunta_a_quien_ve(d) or PREGUNTA_DEL_CANAL.get(canal, ""))
    if canal == "papasia" and not re.search(r"sustituye", desc, re.I):
        partes.append(AVISO_PEDIATRA)
    etiquetas = [h if str(h).startswith("#") else f"#{h}" for h in d.get("hashtags", []) if str(h).strip()]
    propia = ETIQUETA_DEL_CANAL.get(canal)
    if propia:
        etiquetas = [propia] + [e for e in etiquetas if e.lower() != propia.lower()]
    if etiquetas:
        partes.append(" ".join(etiquetas[:MAX_HASHTAGS]))
    return "\n\n".join(p for p in partes if p)


def comentario_fuentes(d: dict) -> str | None:
    """Las ligas de las fuentes del guion (máximo 3), para el primer comentario."""
    crudo = json.dumps([(d.get("_schema") or {}).get("fuentes"), d.get("fuentes")], ensure_ascii=False)
    ligas = []
    for u in re.findall(r"https?://[^\s\"'<>)\]]+", crudo):
        u = u.rstrip(".,;:")
        if u not in ligas:
            ligas.append(u)
    if not ligas:
        return None
    return "📚 Fuentes de este video:\n" + "\n".join(ligas[:3])


# ---------- qué toca ----------

SERIE = re.compile(r"^(.*?)\s*\((\d+)\s*/\s*(\d+)\)\s*$")


def primera_parte(elegido: tuple[Path, Path], cola: list[tuple[Path, Path]]) -> tuple[Path, Path]:
    """Una serie ("Caso X (3/3)") sale en orden: si toca una parte, primero va
    la parte más baja que todavía no salió (29/11/2026: la 3/3 de Ariadna
    Fernanda salió antes que la 1 y la 2)."""
    m = SERIE.match(titulo_guion(elegido[1]))
    if not m:
        return elegido
    partes = []
    for v in cola:
        mv = SERIE.match(titulo_guion(v[1]))
        if mv and mv.group(1).strip().lower() == m.group(1).strip().lower():
            partes.append((int(mv.group(2)), v))
    return min(partes, key=lambda x: x[0])[1]


# Qué NO sale aunque esté archivado (29/11/2026, Javier preguntó si así se atrae audiencia):
LOTES_DE_PRUEBA = ("prueba", "poc", "piloto", "comparacion")
LOTES_DE_ACTUALIDAD = ("viral", "redes", "polemica", "noticia")
VIGENCIA_CORTA = ("conversacion", "noticia")
DIAS_ACTUALIDAD = 3  # como "polémica y viral: máximo 3 días"


def motivo_para_no_publicar(c: pz.Canal, mp4: Path, guion: Path, ahora: float) -> str | None:
    lote = mp4.relative_to(c.lotes).parts[0].lower() if mp4.is_relative_to(c.lotes) else ""
    if lote.startswith(LOTES_DE_PRUEBA):
        return "lote de prueba"
    d = json.loads(guion.read_text(encoding="utf-8"))
    if d.get("verificar_antes_de_publicar"):
        return "tiene datos por verificar"
    vigencia = str((d.get("_schema") or {}).get("vigencia", "")).lower()
    actualidad = (vigencia in VIGENCIA_CORTA or lote.startswith(LOTES_DE_ACTUALIDAD)
                  or str(d.get("formato", "")).lower() in ("viral", "polemica", "noticia"))
    if actualidad and ahora - mp4.stat().st_mtime > DIAS_ACTUALIDAD * 86400:
        return f"tema de actualidad con más de {DIAS_ACTUALIDAD} días"
    return None


def candidatos(c: pz.Canal, reg: dict) -> list[tuple[Path, Path]]:
    """Del más viejo al más nuevo, sin los ya publicados en Facebook ni los que
    no deben salir (pruebas, datos sin verificar, actualidad vieja)."""
    ahora = time.time()
    return [(mp4, g) for mp4, g in pz.pendientes(c, reg["videos"], set())
            if ahora - mp4.stat().st_mtime > RECIEN_ARCHIVADO_S
            and not (filtra(c) and motivo_para_no_publicar(c, mp4, g, ahora))]


def lugar_de_hoy(reg: dict, ahora: datetime, adelantar: bool,
                 lugares: list[tuple[str, str]] | None = None) -> tuple[str, str] | None:
    """El primer lugar de hoy que ya llegó (o, con `adelantar`, el siguiente) y no está hecho."""
    for hora, tipo in lugares or LUGARES:
        clave = f"{ahora.date().isoformat()} {hora}"
        estado = reg["lugares"].get(clave, {})
        if estado.get("video") or estado.get("perdido"):
            continue
        if adelantar or datetime.fromisoformat(f"{ahora.date().isoformat()}T{hora}") <= ahora:
            return clave, tipo
        return None
    return None


# Programado en Facebook (29/11/2026, Javier: "que no tengamos que tener todo el
# tiempo la PC"): Meta publica sola un Reel con video_state=SCHEDULED. Acepta
# hasta 29 días adelante (60 lo rechaza, medido) y pide 10 min de margen. Los
# horarios cuyo tipo esté en FACEBOOK_EN_VIVO (Dato Mata Gato: "nuevo") NO se
# programan: se publican a su hora con la PC prendida, para que lo recién
# generado no espere un mes detrás de lo ya programado.
DIAS_ADELANTE = 28
MARGEN_PROGRAMAR = timedelta(minutes=20)
PROGRAMAR_POR_VUELTA = 8   # ~15 s por Reel; la siguiente vuelta sigue donde quedó


def dias_adelante(c: pz.Canal) -> int:
    return int(env_canal(c).get("FACEBOOK_DIAS_ADELANTE") or DIAS_ADELANTE)


def en_vivo(c: pz.Canal) -> set[str]:
    return {t.strip() for t in (env_canal(c).get("FACEBOOK_EN_VIVO") or "").split(",") if t.strip()}


def lugares_por_programar(reg: dict, ahora: datetime, lugares: list[tuple[str, str]], dias: int,
                          vivos: set[str]) -> list[tuple[str, str, datetime]]:
    """Los horarios libres de hoy a `dias` días, en orden, que se pueden dejar programados."""
    out = []
    for d in range(dias + 1):
        dia = (ahora + timedelta(days=d)).date().isoformat()
        for hora, tipo in lugares:
            cuando = datetime.fromisoformat(f"{dia}T{hora}")
            estado = reg["lugares"].get(f"{dia} {hora}", {})
            if tipo in vivos or cuando <= ahora + MARGEN_PROGRAMAR or estado.get("video") or estado.get("perdido"):
                continue
            out.append((f"{dia} {hora}", tipo, cuando))
    return out


def sincronizar(c: pz.Canal, pagina: str, token: str, reg: dict) -> int:
    """Lo que YA está publicado en la página entra al registro, aunque no lo haya
    subido este programa (p. ej. lo de julio con illustrated-narrator): así nunca se
    repite un video (Javier, 29/11/2026). Se reconoce por el título, o por la primera
    línea de la descripción si el Reel no tiene título."""
    ids = {v.get("videoId") for v in reg["videos"].values()}
    nuevos, url, campos = 0, f"{GRAPH}/{pagina}/videos", {"fields": "id,title,description,created_time",
                                                           "limit": 100, "access_token": token}
    for _ in range(10):  # 1000 videos
        try:
            r = graph("GET", url, campos)
        except ErrorMeta as e:
            print(f"  (sincronizar con la página: {e})")
            break
        for x in r.get("data", []):
            nombre = (x.get("title") or (x.get("description") or "").split("\n")[0]).strip()
            base = pz.normalizar(nombre)
            if base and base not in reg["videos"] and x["id"] not in ids:
                reg["videos"][base] = {"videoId": x["id"], "titulo": nombre, "sale": x.get("created_time", "")[:16],
                                       "url": f"https://www.facebook.com/reel/{x['id']}",
                                       "publicado": "ya estaba en la página"}
                nuevos += 1
        url, campos = (r.get("paging") or {}).get("next"), None
        if not url:
            break
    if nuevos:
        pz.guardar_json(registro_de(c), reg)
        print(f"  {nuevos} videos que ya estaban en la página quedan anotados (no se repiten)")
    return nuevos


def conteo(c: pz.Canal, reg: dict) -> dict:
    ya = datetime.now(pz.TZ).replace(tzinfo=None).isoformat(timespec="minutes")
    publicados = [v for v in reg["videos"].values() if v.get("sale", "") <= ya]
    programados = sorted((v for v in reg["videos"].values() if v.get("sale", "") > ya), key=lambda v: v["sale"])
    return {"publicados": len(publicados), "programados": len(programados), "pendientes": len(candidatos(c, reg)),
            "ultimo_programado": programados[-1]["sale"] if programados else None, "proximos": programados[:5]}


def _subir(c: pz.Canal, cred: tuple[str, str], reg: dict, cola: list, clave: str, tipo: str,
           cuando: datetime | None) -> bool:
    """Sube el video que toca a ese horario: ya (cuando=None) o programado en Facebook.
    Lo saca de `cola`. False si falló (y lo anota, con aviso al primer intento)."""
    mp4, guion = primera_parte(cola[-1] if tipo == "nuevo" else cola[0], cola)
    cola.remove((mp4, guion))
    titulo = titulo_guion(guion)
    # Última revisión contra el registro en disco: nunca dos veces el mismo video.
    en_disco = pz.leer_json(registro_de(c), {"videos": {}})["videos"]
    if pz.base_video(mp4) in en_disco or pz.normalizar(titulo) in en_disco:
        print(f"  ya estaba en Facebook, lo salto: {titulo[:60]}")
        return True
    datos = json.loads(guion.read_text(encoding="utf-8"))
    try:
        vid = publicar_reel(*cred, mp4, titulo, texto_facebook(c.nombre, datos), programar=cuando)
    except Exception as e:  # noqa: BLE001
        estado = reg["lugares"].setdefault(clave, {})
        estado["intentos"] = estado.get("intentos", 0) + 1
        estado["error"] = str(e)[:500]
        if estado["intentos"] >= INTENTOS_MAX:
            estado["perdido"] = True
        pz.guardar_json(registro_de(c), reg)
        print(f"  ✗ {clave} {mp4.name}: {e}")
        if estado["intentos"] == 1 or estado.get("perdido"):
            telegram(c, f"❌ Facebook ({c.nombre}) no pudo {'programar' if cuando else 'publicar'} «{titulo}» "
                        f"({clave})" + (" — me rindo con ese lugar" if estado.get("perdido") else
                                        ", reintento en 15 min")
                        + f".\n\n{e}" + ("\n\nSi dice 190 / OAuth, hay que renovar el token de la página."
                                         if "190" in str(e) or "OAuth" in str(e) else ""))
        return False
    base = pz.base_video(mp4)
    sale = (cuando or datetime.now(pz.TZ).replace(tzinfo=None)).isoformat(timespec="minutes")
    com = comentario_fuentes(datos)
    reg["videos"][base] = {"videoId": vid, "url": f"https://www.facebook.com/reel/{vid}", "lugar": clave,
                           "titulo": titulo, "archivo": str(mp4), "sale": sale,
                           "publicado": "programado en Facebook" if cuando else sale,
                           **({"comentario": com, "comentario_estado": "pendiente"} if com else {})}
    reg["lugares"][clave] = {"video": base, "videoId": vid, **({"programado_fb": True} if cuando else {})}
    pz.guardar_json(registro_de(c), reg)
    print(f"  {'📅' if cuando else '✓'} {clave} ({tipo}) {titulo[:60]}  https://www.facebook.com/reel/{vid}")
    if not cuando:
        telegram(c, f"✅ Publicado en Facebook ({clave[-5:]}): {titulo}\nhttps://www.facebook.com/reel/{vid}")
    return True


def una_vuelta(c: pz.Canal, confirmar: bool, adelantar: bool) -> None:
    cred = credenciales(c)
    if not cred:
        print(f"{c.nombre}: sin FACEBOOK_PAGE_ID/FACEBOOK_PAGE_TOKEN en {c.env.name}; lo salto")
        return
    reg = pz.leer_json(registro_de(c), {"videos": {}, "lugares": {}})
    ahora = datetime.now(pz.TZ).replace(tzinfo=None)
    if confirmar:
        sincronizar(c, *cred, reg)
        comentarios_pendientes(c, cred[1], reg)
        if ahora.hour >= 23 and reg.get("metricas_dia") != ahora.date().isoformat():
            try:
                guardar_metricas(c, cred[1], reg)
                reg["metricas_dia"] = ahora.date().isoformat()
                pz.guardar_json(registro_de(c), reg)
            except Exception as e:  # noqa: BLE001 -- las métricas nunca frenan la publicación
                print(f"  (métricas: {e})")
    cola = candidatos(c, reg)
    lugares = lugares_de(c)
    hechos_hoy = [k for k, v in reg["lugares"].items() if k.startswith(ahora.date().isoformat()) and v.get("video")]
    futuros = lugares_por_programar(reg, ahora, lugares, dias_adelante(c), en_vivo(c))
    programados = sum(1 for k, v in reg["lugares"].items() if v.get("programado_fb") and k > ahora.isoformat(" "))
    print(f"{c.nombre}: {len(cola)} videos sin subir a Facebook; hoy van {len(hechos_hoy)} de {len(lugares)}; "
          f"{programados} programados en Facebook; {len(futuros)} horarios libres por programar")
    ahora_toca = lugar_de_hoy(reg, ahora, adelantar, lugares)
    if not confirmar:
        if ahora_toca and cola:
            mp4, guion = primera_parte(cola[-1] if ahora_toca[1] == "nuevo" else cola[0], cola)
            print(f"  ya: {ahora_toca[0]} ({ahora_toca[1]}) {mp4.name}")
            print("\n".join("    | " + l for l in texto_facebook(c.nombre, json.loads(
                guion.read_text(encoding="utf-8"))).splitlines()))
        for clave, tipo, _ in futuros[:PROGRAMAR_POR_VUELTA]:
            print(f"  se programaría: {clave} ({tipo})")
        print("  Nada se envió (falta --confirmar).")
        return
    if not pz.tomar_candado(candado := c.raiz / "facebook_publicar.lock"):
        print("  otra corrida está publicando este canal")
        return
    try:
        if ahora_toca and cola:
            _subir(c, cred, reg, cola, ahora_toca[0], ahora_toca[1], None)
        hechos = []
        for clave, tipo, cuando in futuros[:PROGRAMAR_POR_VUELTA]:
            if not cola:
                print("  no quedan videos para programar")
                break
            if not _subir(c, cred, reg, cola, clave, tipo, cuando):
                break
            hechos.append(clave)
        if hechos:
            restantes = len(futuros) - len(hechos)
            telegram(c, f"📅 Facebook ({c.nombre}): programé {len(hechos)} Reels, del {hechos[0]} al {hechos[-1]}. "
                        "Facebook los publica solo aunque la PC esté apagada."
                        + (f" Faltan {restantes} horarios; sigo en la próxima vuelta." if restantes and cola else ""))
    finally:
        candado.unlink(missing_ok=True)


def comentarios_pendientes(c: pz.Canal, token: str, reg: dict) -> None:
    """El primer comentario (fuentes) va cuando el Reel ya existe; Meta a veces
    lo rechaza mientras procesa el video, así que se reintenta en cada vuelta.
    Sin el permiso pages_manage_engagement (#200) quedan pendientes sin gastar
    intentos y se vuelve a probar al día siguiente."""
    hoy = datetime.now(pz.TZ).date().isoformat()
    if reg.get("comentarios_sin_permiso") == hoy:
        return
    for base, v in reg["videos"].items():
        if v.get("comentario_estado") != "pendiente":
            continue
        if v.get("sale", "") > datetime.now(pz.TZ).replace(tzinfo=None).isoformat(timespec="minutes"):
            continue  # programado: el Reel todavía no sale
        try:
            r = graph("POST", f"{GRAPH}/{v['videoId']}/comments",
                      {"message": v["comentario"], "access_token": token})
            v.update(comentario_estado="hecho", comentarioId=r.get("id"))
            print(f"  💬 comentario con fuentes en {base}")
        except Exception as e:  # noqa: BLE001
            if "(#200)" in str(e):
                reg["comentarios_sin_permiso"] = hoy
                pz.guardar_json(registro_de(c), reg)
                print("  (comentarios: falta el permiso pages_manage_engagement en el token; mañana lo reintento)")
                return
            v["comentario_intentos"] = v.get("comentario_intentos", 0) + 1
            if v["comentario_intentos"] >= INTENTOS_MAX:
                v["comentario_estado"] = f"falló: {str(e)[:200]}"
            print(f"  (comentario de {base}: {e})")
        pz.guardar_json(registro_de(c), reg)


METRICAS = ["blue_reels_play_count", "post_impressions_unique", "post_video_avg_time_watched",
            "fb_reels_replay_count"]
COLUMNAS = ["video", "titulo", "lugar", "hora", "tipo", "lote", "vigencia", "duracion_s", "reproducciones",
            "alcance", "visto_prom_s", "pct_visto", "repeticiones", "reacciones", "comentarios", "url"]


def _duracion(video: Path) -> float | None:
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                            str(video)], capture_output=True, text=True, timeout=60)
        return round(float(r.stdout.strip()), 1)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def leer_metricas(video_id: str, token: str) -> dict:
    fila: dict = {}
    try:
        datos = graph("GET", f"{GRAPH}/{video_id}/video_insights",
                      {"metric": ",".join(METRICAS), "access_token": token})["data"]
        val = {x["name"]: (x.get("values") or [{}])[0].get("value") for x in datos}
        fila.update(reproducciones=val.get("blue_reels_play_count"), alcance=val.get("post_impressions_unique"),
                    repeticiones=val.get("fb_reels_replay_count"),
                    visto_prom_s=round(val["post_video_avg_time_watched"] / 1000, 1)
                    if isinstance(val.get("post_video_avg_time_watched"), (int, float)) else None)
    except ErrorMeta as e:
        fila["reproducciones"] = "sin permiso read_insights" if "read_insights" in str(e) else f"error: {e}"[:80]
    r = graph("GET", f"{GRAPH}/{video_id}", {"fields": "comments.summary(true).limit(0),"
                                                       "likes.summary(true).limit(0)", "access_token": token})
    fila["comentarios"] = (r.get("comments") or {}).get("summary", {}).get("total_count")
    fila["reacciones"] = (r.get("likes") or {}).get("summary", {}).get("total_count")
    return fila


def guardar_metricas(c: pz.Canal, token: str, reg: dict) -> Path:
    import csv
    guiones = pz.indice_guiones(c)
    tipos = dict(lugares_de(c))
    filas = []
    ya = datetime.now(pz.TZ).replace(tzinfo=None).isoformat(timespec="minutes")
    for base, v in reg["videos"].items():
        if v.get("sale", "") > ya:
            continue  # programado, todavía no sale
        archivo = Path(v.get("archivo", ""))
        g = guiones.get(pz.normalizar(v.get("titulo", "")))
        vigencia = str(((json.loads(g.read_text(encoding="utf-8")).get("_schema") or {}) if g else {})
                       .get("vigencia", "")) or None
        hora = v.get("lugar", "")[-5:]
        fila = {"video": base, "titulo": v.get("titulo"), "lugar": v.get("lugar"), "hora": hora,
                "tipo": tipos.get(hora), "vigencia": vigencia, "url": v.get("url"),
                "lote": archivo.relative_to(c.lotes).parts[0] if archivo.is_relative_to(c.lotes) else None,
                "duracion_s": _duracion(archivo) if archivo.exists() else None,
                **leer_metricas(v["videoId"], token)}
        if isinstance(fila.get("visto_prom_s"), float) and fila.get("duracion_s"):
            fila["pct_visto"] = round(100 * fila["visto_prom_s"] / fila["duracion_s"])
        filas.append(fila)
    salida = c.raiz / "facebook_metricas.csv"
    with salida.open("w", newline="", encoding="utf-8-sig") as f:  # utf-8-sig: Excel lee los acentos
        w = csv.DictWriter(f, fieldnames=COLUMNAS, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)
    print(f"  métricas de {len(filas)} Reels -> {salida}")
    return salida


def resumen_metricas(c: pz.Canal) -> None:
    import csv
    from collections import defaultdict
    ruta = c.raiz / "facebook_metricas.csv"
    if not ruta.exists():
        return print(f"{c.nombre}: todavía no hay {ruta.name}")
    filas = list(csv.DictReader(ruta.open(encoding="utf-8-sig")))
    print(f"\n{c.nombre}: {len(filas)} Reels")
    for campo in ("hora", "lote"):
        grupos = defaultdict(list)
        for f in filas:
            clave = f[campo] if campo == "hora" else re.sub(r"[-_]?\d{4}.*", "", f[campo] or "") or "fecha"
            grupos[clave].append(f)
        print(f"  por {campo}:")
        for k, fs in sorted(grupos.items()):
            def prom(col):
                xs = [float(f[col]) for f in fs if f.get(col) and f[col].replace(".", "", 1).isdigit()]
                return f"{sum(xs) / len(xs):.0f}" if xs else "—"
            print(f"    {k:<14} {len(fs):>3} reels · reproducciones {prom('reproducciones'):>6} · "
                  f"% visto {prom('pct_visto'):>4} · comentarios {prom('comentarios'):>4}")


# ---------- token de página ----------

PAGINA_DEL_CANAL = {"datomatagato": "dato", "papasia": "papás"}


def sacar_token(canales: list[pz.Canal], token_usuario: str, nombre_pagina: str | None) -> None:
    """Token corto de usuario (Graph API Explorer, permisos pages_show_list,
    pages_manage_posts, pages_read_engagement, pages_manage_engagement, read_insights) -> de larga
    duración -> token de página que no vence, uno por canal, en su .env.
    Para comentar como página hace falta también pages_manage_engagement."""
    base = dotenv_values(pz.RAIZ_BOT / ".env")
    app, secreto = base.get("META_APP_ID"), base.get("META_APP_SECRET")
    if not (app and secreto):
        sys.exit("Falta META_APP_ID / META_APP_SECRET en el .env base del bot")
    largo = graph("GET", f"{GRAPH}/oauth/access_token", {
        "grant_type": "fb_exchange_token", "client_id": app, "client_secret": secreto,
        "fb_exchange_token": token_usuario})["access_token"]
    paginas = graph("GET", f"{GRAPH}/me/accounts", {"access_token": largo, "fields": "id,name,access_token"})["data"]
    if not paginas:
        sys.exit("Ese usuario no administra ninguna página (o faltó marcar la página al dar permisos)")
    for c in canales:
        busca = pz.normalizar(nombre_pagina or PAGINA_DEL_CANAL[c.nombre])
        # Primero por ID (--pagina 1033… o el FACEBOOK_PAGE_ID ya anotado en el .env
        # del canal): un cambio de nombre tarda días en revisión, y mientras la página
        # de papasia seguía llamándose "Construyeconia" (29/11/2026).
        por_id = nombre_pagina if (nombre_pagina or "").isdigit() else env_canal(c).get("FACEBOOK_PAGE_ID")
        elegida = ([p for p in paginas if por_id and p["id"] == por_id]
                   or [p for p in paginas if busca in pz.normalizar(p["name"])])
        if len(elegida) != 1:
            print(f"{c.nombre}: no encontré una sola página con «{busca}». Páginas que administra:")
            for p in paginas:
                print(f"  {p['id']}  {p['name']}")
            print("  (marca la página al dar permisos, o usa --canal X --pagina \"parte del nombre\")")
            continue
        _guardar_pagina(c, elegida[0])


def _guardar_pagina(c: pz.Canal, p: dict) -> None:
    lineas = [l for l in (c.env.read_text(encoding="utf-8").splitlines() if c.env.exists() else [])
              if not l.startswith(("FACEBOOK_PAGE_ID=", "FACEBOOK_PAGE_TOKEN="))]
    lineas += [f"# Facebook: página «{p['name']}» ({datetime.now().date()}, tools/publicar_facebook.py token)",
               f"FACEBOOK_PAGE_ID={p['id']}", f"FACEBOOK_PAGE_TOKEN={p['access_token']}"]
    c.env.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    print(f"Listo: {c.nombre} publicará en «{p['name']}» ({p['id']}); guardado en {c.env.name}")


# ---------- tarea de Windows ----------

def instalar() -> None:
    pyw = Path(sys.executable).with_name("pythonw.exe")
    accion = f'"{pyw}" "{Path(__file__).resolve()}" --confirmar'
    r = subprocess.run(["schtasks", "/create", "/f", "/tn", TAREA, "/tr", accion, "/sc", "minute", "/mo", "15"],
                       capture_output=True, text=True)
    print(TAREA, "->", (r.stdout or r.stderr).strip())


def main() -> None:
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    else:  # pythonw (la tarea de Windows): sin consola, al log
        sys.stdout = sys.stderr = open(pz.ENTRADA_BASE / "facebook.log", "a", encoding="utf-8", buffering=1)
        print(f"--- {datetime.now(pz.TZ).isoformat(timespec='minutes')}")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("accion", nargs="?", choices=["token", "metricas", "estado", "instalar", "desinstalar"])
    ap.add_argument("token_usuario", nargs="?")
    ap.add_argument("--canal", choices=sorted(pz.CANALES), help="default: los dos")
    ap.add_argument("--pagina", help="con `token`: parte del nombre de la página")
    ap.add_argument("--ya", action="store_true", help="adelanta el siguiente lugar de hoy")
    ap.add_argument("--confirmar", action="store_true", help="publica de verdad")
    a = ap.parse_args()
    if a.accion == "instalar":
        return instalar()
    if a.accion == "desinstalar":
        r = subprocess.run(["schtasks", "/delete", "/f", "/tn", TAREA], capture_output=True, text=True)
        return print((r.stdout or r.stderr).strip())
    if a.accion == "token":
        if not a.token_usuario:
            sys.exit("Uso: publicar_facebook.py token <TOKEN_DE_USUARIO>  (o --canal X ... --pagina NOMBRE)")
        if a.pagina and not a.canal:
            sys.exit("--pagina va con --canal")
        canales = [pz.Canal(a.canal)] if a.canal else [pz.Canal(n) for n in sorted(pz.CANALES)]
        return sacar_token(canales, a.token_usuario, a.pagina)
    if a.accion == "estado":
        for nombre in ([a.canal] if a.canal else sorted(pz.CANALES)):
            c = pz.Canal(nombre)
            n = conteo(c, pz.leer_json(registro_de(c), {"videos": {}, "lugares": {}}))
            print(f"{nombre}: {n['publicados']} publicados · {n['programados']} programados en Facebook "
                  f"(hasta {n['ultimo_programado'] or '—'}) · {n['pendientes']} por subir")
            for v in n["proximos"]:
                print(f"   {v['sale']}  {v.get('titulo', '')[:70]}")
        return None
    if a.accion == "metricas":
        for nombre in ([a.canal] if a.canal else sorted(pz.CANALES)):
            c = pz.Canal(nombre)
            if (cred := credenciales(c)):
                guardar_metricas(c, cred[1], pz.leer_json(registro_de(c), {"videos": {}, "lugares": {}}))
                resumen_metricas(c)
        return None
    for nombre in ([a.canal] if a.canal else sorted(pz.CANALES)):
        try:
            una_vuelta(pz.Canal(nombre), a.confirmar, a.ya)
        except Exception as e:  # noqa: BLE001 -- un canal no tumba al otro
            print(f"{nombre}: falló la vuelta: {e}")


if __name__ == "__main__":
    main()
