"""Publica en la Página de Facebook de cada canal, 2 Reels al día, por la Graph API (gratis).

    python tools/publicar_facebook.py                       # muestra qué toca hoy (no publica)
    python tools/publicar_facebook.py --confirmar           # publica lo que ya toca (lo corre la tarea)
    python tools/publicar_facebook.py --canal papasia --ya --confirmar   # adelanta el siguiente lugar de hoy
    python tools/publicar_facebook.py --canal papasia token <TOKEN_DE_USUARIO> [--pagina "Papás con IA"]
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
con la etiqueta de IA de Meta (is_ai_generated). Texto = titulo + descripcion +
hashtags del guion.json, igual que en TikTok.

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
from datetime import datetime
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


def publicar_reel(pagina: str, token: str, video: Path, titulo: str, texto: str) -> str:
    base = f"{GRAPH}/{pagina}/video_reels"
    vid = graph("POST", base, {"upload_phase": "start", "access_token": token})["video_id"]
    subida = graph("POST", f"{RUPLOAD}/{vid}", cuerpo=video.read_bytes(), timeout=900, cabeceras={
        "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(video.stat().st_size)})
    if not subida.get("success"):
        raise ErrorMeta(f"subida sin éxito: {subida}")
    fin = graph("POST", base, {"upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
                               "title": titulo, "description": texto, "is_ai_generated": "true",
                               "access_token": token})
    if not fin.get("success"):
        raise ErrorMeta(f"finish sin éxito: {fin}")
    return vid


def titulo_guion(guion: Path) -> str:
    return json.loads(guion.read_text(encoding="utf-8")).get("titulo", "").strip()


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
    actualidad = vigencia in VIGENCIA_CORTA or lote.startswith(LOTES_DE_ACTUALIDAD)         or str(d.get("formato", "")).lower() in ("viral", "polemica", "noticia")
    if actualidad and ahora - mp4.stat().st_mtime > DIAS_ACTUALIDAD * 86400:
        return f"tema de actualidad con más de {DIAS_ACTUALIDAD} días"
    return None


def candidatos(c: pz.Canal, reg: dict) -> list[tuple[Path, Path]]:
    """Del más viejo al más nuevo, sin los ya publicados en Facebook ni los que
    no deben salir (pruebas, datos sin verificar, actualidad vieja)."""
    ahora = time.time()
    return [(mp4, g) for mp4, g in pz.pendientes(c, reg["videos"], set())
            if ahora - mp4.stat().st_mtime > RECIEN_ARCHIVADO_S
            and not motivo_para_no_publicar(c, mp4, g, ahora)]


def lugar_de_hoy(reg: dict, ahora: datetime, adelantar: bool) -> tuple[str, str] | None:
    """El primer lugar de hoy que ya llegó (o, con `adelantar`, el siguiente) y no está hecho."""
    for hora, tipo in LUGARES:
        clave = f"{ahora.date().isoformat()} {hora}"
        estado = reg["lugares"].get(clave, {})
        if estado.get("video") or estado.get("perdido"):
            continue
        if adelantar or datetime.fromisoformat(f"{ahora.date().isoformat()}T{hora}") <= ahora:
            return clave, tipo
        return None
    return None


def una_vuelta(c: pz.Canal, confirmar: bool, adelantar: bool) -> None:
    cred = credenciales(c)
    if not cred:
        print(f"{c.nombre}: sin FACEBOOK_PAGE_ID/FACEBOOK_PAGE_TOKEN en {c.env.name}; lo salto")
        return
    reg = pz.leer_json(registro_de(c), {"videos": {}, "lugares": {}})
    ahora = datetime.now(pz.TZ).replace(tzinfo=None)
    cola = candidatos(c, reg)
    hechos_hoy = [k for k, v in reg["lugares"].items() if k.startswith(ahora.date().isoformat()) and v.get("video")]
    print(f"{c.nombre}: {len(cola)} videos sin publicar en Facebook; hoy van {len(hechos_hoy)} de {len(LUGARES)}")
    lugar = lugar_de_hoy(reg, ahora, adelantar)
    if not lugar:
        print("  nada toca todavía")
        return
    clave, tipo = lugar
    if not cola:
        print(f"  {clave}: no hay videos")
        return
    mp4, guion = primera_parte(cola[-1] if tipo == "nuevo" else cola[0], cola)
    titulo = titulo_guion(guion)
    print(f"  {clave} ({tipo}): {mp4.name}")
    if not confirmar:
        print("  Nada se envió (falta --confirmar).")
        return
    if not pz.tomar_candado(candado := c.raiz / "facebook_publicar.lock"):
        print("  otra corrida está publicando este canal")
        return
    try:
        vid = publicar_reel(*cred, mp4, titulo, pz.texto_publicacion(guion))
    except Exception as e:  # noqa: BLE001
        estado = reg["lugares"].setdefault(clave, {})
        estado["intentos"] = estado.get("intentos", 0) + 1
        estado["error"] = str(e)[:500]
        if estado["intentos"] >= INTENTOS_MAX:
            estado["perdido"] = True
        pz.guardar_json(registro_de(c), reg)
        print(f"  ✗ {e}")
        if estado["intentos"] == 1 or estado.get("perdido"):
            telegram(c, f"❌ Facebook ({c.nombre}) no pudo publicar «{titulo}»"
                        + (" — me rindo con ese lugar" if estado.get("perdido") else ", reintento en 15 min")
                        + f".\n\n{e}" + ("\n\nSi dice 190 / OAuth, hay que renovar el token de la página."
                                         if "190" in str(e) or "OAuth" in str(e) else ""))
        return
    finally:
        candado.unlink(missing_ok=True)
    url = f"https://www.facebook.com/reel/{vid}"
    base = pz.base_video(mp4)
    reg["videos"][base] = {"videoId": vid, "url": url, "lugar": clave, "titulo": titulo, "archivo": str(mp4),
                           "publicado": datetime.now(pz.TZ).isoformat(timespec="minutes")}
    reg["lugares"][clave] = {"video": base, "videoId": vid}
    pz.guardar_json(registro_de(c), reg)
    print(f"  ✓ {url}")
    telegram(c, f"✅ Publicado en Facebook ({clave[-5:]}): {titulo}\n{url}")


# ---------- token de página ----------

def sacar_token(c: pz.Canal, token_usuario: str, nombre_pagina: str | None) -> None:
    """Token corto de usuario (Graph API Explorer, permisos pages_show_list,
    pages_manage_posts, pages_read_engagement) -> de larga duración ->
    token de página que no vence. Lo guarda en el .env del canal."""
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
    elegida = [p for p in paginas if nombre_pagina and nombre_pagina.lower() in p["name"].lower()]
    if len(elegida) != 1:
        print("Páginas que administra:")
        for p in paginas:
            print(f"  {p['id']}  {p['name']}")
        sys.exit("Repite con --pagina \"parte del nombre\" para elegir una sola")
    p = elegida[0]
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
    ap.add_argument("accion", nargs="?", choices=["token", "instalar", "desinstalar"])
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
        if not (a.canal and a.token_usuario):
            sys.exit("Uso: publicar_facebook.py --canal papasia token <TOKEN_DE_USUARIO> [--pagina NOMBRE]")
        return sacar_token(pz.Canal(a.canal), a.token_usuario, a.pagina)
    for nombre in ([a.canal] if a.canal else sorted(pz.CANALES)):
        try:
            una_vuelta(pz.Canal(nombre), a.confirmar, a.ya)
        except Exception as e:  # noqa: BLE001 -- un canal no tumba al otro
            print(f"{nombre}: falló la vuelta: {e}")


if __name__ == "__main__":
    main()
