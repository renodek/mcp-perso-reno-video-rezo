"""
RENEL Images MCP — génère des visuels via Hermes Agent (abonnement ChatGPT/Codex)
et les publie dans un dossier web public pour Postiz.

Outils exposés :
  - generer_image(prompt, format, qualite) -> URL publique de l'image
  - rendre_video(...) -> URL MP4 d'une vidéo de motion design (Remotion)
  - enregistrer_ressource / lister_ressources / traiter_commentaires / test_meta / repondre_commentaire
    -> réponses publiques automatiques aux commentaires « mot-clé » sous les posts Facebook
  - etat_service() -> diagnostic rapide (Hermes, dossier, quotas du jour)
"""
from __future__ import annotations

import asyncio
import base64
import datetime as dt
import json
import os
import random
import re
import shutil
import subprocess
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import uuid
import wave
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import FileResponse, PlainTextResponse, Response

# ---------------------------------------------------------------- configuration
def _env(name: str, default: str | None = None) -> str:
    val = os.environ.get(name, default)
    if val is None or val == "":
        raise SystemExit(f"Variable d'environnement manquante : {name}")
    return val

SECRET = _env("MCP_SECRET")                       # chemin secret de l'URL MCP
IMAGES_DIR = Path(_env("IMAGES_DIR"))             # dossier appartenant à l'utilisateur du service (web14)
PUBLIC_BASE_URL = _env("PUBLIC_BASE_URL").rstrip("/")   # ex. https://mcp-images.renauddekpon.store/media
HERMES_BIN = os.environ.get("HERMES_BIN", "hermes")
HERMES_EXTRA_ARGS = os.environ.get("HERMES_EXTRA_ARGS", "-Q").split()
TIMEOUT_S = int(os.environ.get("HERMES_TIMEOUT", "300"))
DAILY_LIMIT = int(os.environ.get("DAILY_LIMIT", "6"))
RETENTION_DAYS = int(os.environ.get("RETENTION_DAYS", "30"))
# Vidéos Remotion (optionnel : laisser REMOTION_DIR vide pour désactiver)
REMOTION_DIR = os.environ.get("REMOTION_DIR", "")
REMOTION_BROWSER = os.environ.get("REMOTION_BROWSER", "")   # chemin chrome-headless-shell, facultatif
VIDEO_DAILY_LIMIT = int(os.environ.get("VIDEO_DAILY_LIMIT", "3"))
# Voix off Piper (laisser PIPER_PYTHON vide pour désactiver la voix)
PIPER_PYTHON = os.environ.get("PIPER_PYTHON", "")          # ex. /opt/renel-voix/venv/bin/python
PIPER_DATA_DIR = os.environ.get("PIPER_DATA_DIR", "/opt/renel-voix/voix")
PIPER_VOICES = [v.strip() for v in os.environ.get("PIPER_VOICES", "fr_FR-siwis-medium,fr_FR-upmc-medium").split(",") if v.strip()]
# Voix off ElevenLabs (moteur principal si ELEVENLABS_API_KEY est défini ; Piper reste le secours)
ELEVENLABS_API_KEY = os.environ.get("ELEVENLABS_API_KEY", "").strip()
ELEVENLABS_VOICE_IDS = [v.strip() for v in os.environ.get("ELEVENLABS_VOICE_IDS", "").split(",")
                        if re.fullmatch(r"[A-Za-z0-9_-]{8,64}", v.strip())]
ELEVENLABS_MODEL = (os.environ.get("ELEVENLABS_MODEL_ID") or os.environ.get("ELEVENLABS_MODEL", "eleven_v4")).strip()
VIDEO_TIMEOUT_S = int(os.environ.get("VIDEO_TIMEOUT", "420"))
# Commentaires Facebook (réponses publiques automatiques aux mots-clés)
META_PAGE_TOKEN = os.environ.get("META_PAGE_TOKEN", "")
META_PAGE_ID = os.environ.get("META_PAGE_ID", "")
# Postiz Cloud (optionnel : POSTIZ_API_KEY vide ou absente -> envoi desactive, serveur inchangé)
POSTIZ_API_KEY = os.environ.get("POSTIZ_API_KEY", "").strip()
POSTIZ_API_URL = os.environ.get("POSTIZ_API_URL", "https://api.postiz.com/public/v1").rstrip("/")
GRAPH_URL = os.environ.get("GRAPH_URL", "https://graph.facebook.com/v25.0").rstrip("/")
DATA_DIR = Path(os.environ.get("DATA_DIR", "/opt/renel-images-mcp/data"))
REPONSES_MAX_PAR_PASSAGE = int(os.environ.get("REPONSES_MAX_PAR_PASSAGE", "25"))
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8090"))

IMAGES_DIR.mkdir(parents=True, exist_ok=True)
COUNTER_FILE = IMAGES_DIR / ".compteur.json"
_lock = asyncio.Lock()   # une génération à la fois (quota ChatGPT)
_video_lock = asyncio.Lock()   # un rendu vidéo à la fois (CPU/RAM du VPS)

FORMATS = {
    "carre": ("square", "1:1"),
    "paysage": ("landscape", "16:9 (Facebook)"),
    "portrait": ("portrait", "4:5 / 9:16"),
}
IMG_EXT = (".png", ".jpg", ".jpeg", ".webp")

mcp = FastMCP(
    "renel-images",
    instructions=(
        "Génère des visuels pour les réseaux sociaux de RENEL avec Hermes "
        "(GPT-Image-2 via l'abonnement ChatGPT). Renvoie une URL publique à "
        "mettre dans les attachments de Postiz. Quota journalier limité : "
        "réserver aux posts phares, sinon utiliser Unsplash."
    ),
    host=HOST,
    port=PORT,
    streamable_http_path=f"/{SECRET}/mcp",
    stateless_http=True,
    json_response=True,
    # Derrière nginx, le Host reçu est le domaine public : on désactive la
    # protection DNS-rebinding (le secret dans l'URL protège l'accès).
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)

# ---------------------------------------------------------------- utilitaires
def _today() -> str:
    return dt.date.today().isoformat()

def _read_counter() -> dict:
    try:
        data = json.loads(COUNTER_FILE.read_text())
        if data.get("date") == _today():
            data.setdefault("videos", 0)
            return data
    except Exception:
        pass
    return {"date": _today(), "count": 0, "videos": 0}

def _bump_counter(key: str = "count") -> int:
    data = _read_counter()
    data[key] = data.get(key, 0) + 1
    COUNTER_FILE.write_text(json.dumps(data))
    return data[key]

def _cleanup_old() -> None:
    limit = time.time() - RETENTION_DAYS * 86400
    for f in IMAGES_DIR.glob("renel-*"):
        try:
            if f.stat().st_mtime < limit:
                f.unlink()
        except OSError:
            pass

def _is_image(p: Path) -> bool:
    try:
        head = p.read_bytes()[:12]
    except OSError:
        return False
    return (head.startswith(b"\x89PNG") or head.startswith(b"\xff\xd8")
            or (head[:4] == b"RIFF" and head[8:12] == b"WEBP"))

HERMES_HOME = os.environ.get("HERMES_HOME", "")
ALLOW_URL_FALLBACK = False  # durcissement : ne pas télécharger les URL trouvées dans la sortie d'Hermes


def _allowed_source(p: Path) -> bool:
    """Durcissement : seules les images générées par Hermes (son cache) peuvent être copiées vers /media."""
    try:
        return bool(HERMES_HOME) and p.resolve().is_relative_to(Path(HERMES_HOME).resolve() / "cache" / "generated")
    except OSError:
        return False


def _fallback_from_output(output: str, target_stem: Path) -> Path | None:
    """Si Hermes n'a pas copié le fichier, on cherche un chemin ou une URL d'image dans sa réponse."""
    for m in re.findall(r"(/[^\s'\"`<>()]+\.(?:png|jpe?g|webp))", output, re.I):
        p = Path(m)
        if p.is_file() and _allowed_source(p) and _is_image(p):
            dest = target_stem.with_suffix(p.suffix.lower())
            shutil.copyfile(p, dest)
            return dest
    if not ALLOW_URL_FALLBACK:
        return None
    for m in re.findall(r"(https?://[^\s'\"`<>()]+)", output):
        try:
            dest = target_stem.with_suffix(".png")
            with urllib.request.urlopen(m, timeout=60) as r, open(dest, "wb") as f:
                f.write(r.read())
            if _is_image(dest):
                return dest
            dest.unlink(missing_ok=True)
        except Exception:
            continue
    return None

async def _run_hermes(query: str) -> tuple[int, str]:
    proc = await asyncio.create_subprocess_exec(
        HERMES_BIN, "chat", *HERMES_EXTRA_ARGS, "-q", query,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
    )
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=TIMEOUT_S)
    except asyncio.TimeoutError:
        proc.kill()
        return 124, f"Délai dépassé ({TIMEOUT_S}s)"
    return proc.returncode or 0, out.decode("utf-8", "replace")

# ---------------------------------------------------------------- routes HTTP publiques
_NAME_RE = re.compile(r"^renel-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}\.(png|jpe?g|webp|mp4)$")
_MIME = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp", "mp4": "video/mp4"}

@mcp.custom_route("/media/{name}", methods=["GET", "HEAD"])
async def media(request: Request) -> Response:
    """Sert les images générées (Postiz et Facebook viennent les chercher ici)."""
    name = request.path_params["name"]
    path = IMAGES_DIR / name
    if not _NAME_RE.match(name) or not path.is_file():
        return PlainTextResponse("Introuvable", status_code=404)
    ext = name.rsplit(".", 1)[1].lower()
    return FileResponse(path, media_type=_MIME[ext], headers={"Cache-Control": "public, max-age=86400"})

@mcp.custom_route("/sante", methods=["GET"])
async def sante(request: Request) -> Response:
    return PlainTextResponse("ok")


# ---------------------------------------------------------------- commentaires Facebook
DATA_DIR.mkdir(parents=True, exist_ok=True)
RESSOURCES_FILE = DATA_DIR / "ressources.json"
REPONDUS_FILE = DATA_DIR / "commentaires_repondus.json"
_meta_lock = asyncio.Lock()

REPONSES_TYPES = [
    "Avec plaisir 🙌 Voici l'accès : {lien}",
    "Merci pour votre intérêt ! 👉 {lien}",
    "C'est par ici 👇 {lien}",
    "Voici le lien promis : {lien} Bonne découverte !",
]

def _norm(texte: str) -> str:
    """minuscules, sans accents ni ponctuation, espaces simples"""
    t = unicodedata.normalize("NFKD", texte or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", t)).strip()

def _charger(path: Path, defaut):
    try:
        return json.loads(path.read_text())
    except Exception:
        return defaut

def _sauver(path: Path, data) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    tmp.replace(path)

def _graph(method: str, chemin: str, params: dict | None = None) -> dict:
    params = dict(params or {})
    params["access_token"] = META_PAGE_TOKEN
    url = f"{GRAPH_URL}/{chemin.lstrip('/')}"
    data = None
    if method == "GET":
        url += "?" + urllib.parse.urlencode(params)
    else:
        data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read().decode()).get("error", {})
        except Exception:
            err = {"message": str(e)}
        raise RuntimeError(f"Graph API {e.code} : {err.get('message')} (code {err.get('code')})")

def _posts_recents(jours: int) -> list[dict]:
    since = int(time.time() - jours * 86400)
    res = _graph("GET", f"{META_PAGE_ID}/posts", {"fields": "id,message,created_time,permalink_url", "since": since, "limit": 50})
    return res.get("data", [])

def _commentaires(post_id: str) -> list[dict]:
    res = _graph("GET", f"{post_id}/comments", {
        "fields": "id,message,created_time,from,comments.limit(50){from{id}}",
        "filter": "toplevel", "order": "reverse_chronological", "limit": 100,
    })
    return res.get("data", [])

def _deja_repondu_par_la_page(c: dict) -> bool:
    for r in (c.get("comments") or {}).get("data", []):
        if (r.get("from") or {}).get("id") == META_PAGE_ID:
            return True
    return False

def _traiter_commentaires_sync(dry_run: bool = False) -> dict:
    if not (META_PAGE_TOKEN and META_PAGE_ID):
        return {"ok": False, "erreur": "META_PAGE_TOKEN ou META_PAGE_ID manquant dans .env"}
    ressources = [r for r in _charger(RESSOURCES_FILE, []) if r.get("expire", 0) > time.time()]
    if not ressources:
        return {"ok": True, "reponses": 0, "info": "Aucune ressource active."}
    repondus = set(_charger(REPONDUS_FILE, []))
    envoyees, details, erreurs = 0, [], []
    for post in _posts_recents(7):
        msg = _norm(post.get("message", ""))
        lies = [r for r in ressources if _norm(r["extrait"]) and _norm(r["extrait"]) in msg]
        if not lies:
            continue
        for c in _commentaires(post["id"]):
            if envoyees >= REPONSES_MAX_PAR_PASSAGE:
                break
            if c["id"] in repondus or (c.get("from") or {}).get("id") == META_PAGE_ID:
                continue
            texte = _norm(c.get("message", ""))
            res = next((r for r in lies if re.search(rf"\b{re.escape(_norm(r['mot_cle']))}\b", texte)), None)
            if not res:
                continue
            if _deja_repondu_par_la_page(c):
                repondus.add(c["id"]); continue
            reponse = random.choice(REPONSES_TYPES).format(lien=res["lien"])
            if dry_run:
                details.append({"commentaire": c["id"], "texte": c.get("message", "")[:80], "reponse": reponse}); continue
            try:
                _graph("POST", f"{c['id']}/comments", {"message": reponse})
                repondus.add(c["id"]); envoyees += 1
                details.append({"commentaire": c["id"], "post": post.get("permalink_url"), "mot_cle": res["mot_cle"]})
                time.sleep(2)  # rythme humain, évite les blocages anti-spam
            except Exception as exc:
                erreurs.append(str(exc))
    if not dry_run:
        _sauver(REPONDUS_FILE, sorted(repondus)[-5000:])
    return {"ok": not erreurs, "reponses": envoyees, "details": details[:30], "erreurs": erreurs[:5],
            "simulation": dry_run}

@mcp.tool()
async def enregistrer_ressource(mot_cle: str, lien: str, extrait_post: str, jours: int = 7) -> dict:
    """Associe un post Facebook « Commentez <MOT> pour recevoir le lien » au lien à donner.
    Le serveur répondra publiquement, sous chaque commentaire contenant le mot-clé, avec ce lien.

    Args:
        mot_cle: mot que les lecteurs doivent commenter (ex. "LIEN", "GUIDE"). Un seul mot.
        lien: URL à donner en réponse.
        extrait_post: 6 à 12 mots consécutifs copiés tels quels du TEXTE du post Facebook (sans emoji),
                      qui servent à reconnaître le post une fois publié.
        jours: durée pendant laquelle le serveur répond (7 jours par défaut, 14 au maximum).
    """
    if len(_norm(extrait_post).split()) < 5:
        return {"ok": False, "erreur": "extrait_post trop court : donner au moins 6 mots du texte du post."}
    if not re.match(r"^https?://", lien):
        return {"ok": False, "erreur": "lien invalide (doit commencer par http)."}
    async with _meta_lock:
        data = [r for r in _charger(RESSOURCES_FILE, []) if r.get("expire", 0) > time.time()]
        data.append({"mot_cle": mot_cle.strip(), "lien": lien.strip(), "extrait": extrait_post.strip(),
                     "cree": int(time.time()), "expire": int(time.time() + min(jours, 14) * 86400)})
        _sauver(RESSOURCES_FILE, data)
    return {"ok": True, "ressources_actives": len(data)}

@mcp.tool()
async def lister_ressources() -> dict:
    """Liste les ressources actives (mot-clé, lien, extrait du post, date d'expiration)."""
    data = [r for r in _charger(RESSOURCES_FILE, []) if r.get("expire", 0) > time.time()]
    return {"ressources": [{**r, "expire": dt.datetime.fromtimestamp(r["expire"]).isoformat(timespec="minutes")} for r in data]}

@mcp.tool()
async def traiter_commentaires(simulation: bool = False) -> dict:
    """Répond publiquement aux commentaires contenant un mot-clé enregistré (posts de moins de 7 jours).
    Tourne déjà automatiquement toutes les 10 minutes via cron ; à appeler à la main pour tester.
    simulation=True : montre ce qui serait répondu, sans rien publier."""
    async with _meta_lock:
        try:
            return await asyncio.to_thread(_traiter_commentaires_sync, simulation)
        except Exception as exc:
            return {"ok": False, "erreur": str(exc)}

@mcp.tool()
async def test_meta() -> dict:
    """Vérifie le jeton de Page : nom de la page et 3 derniers posts avec leur nombre de commentaires."""
    if not (META_PAGE_TOKEN and META_PAGE_ID):
        return {"ok": False, "erreur": "META_PAGE_TOKEN ou META_PAGE_ID manquant dans .env"}
    def _t():
        page = _graph("GET", META_PAGE_ID, {"fields": "id,name"})
        posts = _graph("GET", f"{META_PAGE_ID}/posts", {"fields": "id,message,created_time,comments.summary(true).limit(0)", "limit": 3})
        return {"ok": True, "page": page.get("name"), "posts": [
            {"id": p["id"], "date": p.get("created_time"), "debut": (p.get("message") or "")[:70],
             "commentaires": ((p.get("comments") or {}).get("summary") or {}).get("total_count")} for p in posts.get("data", [])]}
    try:
        return await asyncio.to_thread(_t)
    except Exception as exc:
        return {"ok": False, "erreur": str(exc)}

@mcp.tool()
async def repondre_commentaire(comment_id: str, message: str) -> dict:
    """Répond publiquement, au nom de la page RENEL, à un commentaire précis (usage manuel ou test)."""
    async with _meta_lock:
        try:
            res = await asyncio.to_thread(_graph, "POST", f"{comment_id}/comments", {"message": message})
            repondus = set(_charger(REPONDUS_FILE, [])); repondus.add(comment_id)
            _sauver(REPONDUS_FILE, sorted(repondus)[-5000:])
            return {"ok": True, "reponse_id": res.get("id")}
        except Exception as exc:
            return {"ok": False, "erreur": str(exc)}

@mcp.custom_route("/" + SECRET + "/traiter-commentaires", methods=["POST"])
async def route_traiter(request: Request) -> Response:
    """Appelé par cron sur le VPS (curl -X POST http://127.0.0.1:8090/<secret>/traiter-commentaires)."""
    async with _meta_lock:
        try:
            res = await asyncio.to_thread(_traiter_commentaires_sync, False)
        except Exception as exc:
            res = {"ok": False, "erreur": str(exc)}
    return Response(json.dumps(res, ensure_ascii=False), media_type="application/json")

# ---------------------------------------------------------------- outils MCP
# ------------------------------------------------- envoi vers Postiz Cloud
def _postiz_actif() -> bool:
    return bool(POSTIZ_API_KEY)


def _postiz_requete(requete: urllib.request.Request, timeout: int = 120) -> dict:
    with urllib.request.urlopen(requete, timeout=timeout) as rep:
        corps = rep.read().decode("utf-8", "replace")
    try:
        return json.loads(corps)
    except ValueError:
        return {"brut": corps[:500]}


def _envoyer_postiz_sync(fichier: Path, adjust: bool) -> dict:
    """Envoie un fichier local en multipart vers POSTIZ_API_URL/upload (cle brute dans Authorization).
    2 tentatives maximum ; pour une video, attend le statut ready (10 s d intervalle, 3 min au plus)."""
    limite = uuid.uuid4().hex
    corps = b"".join((
        (f'--{limite}\r\nContent-Disposition: form-data; name="file"; filename="{fichier.name}"\r\n'
         "Content-Type: application/octet-stream\r\n\r\n").encode(),
        fichier.read_bytes(),
        f"\r\n--{limite}--\r\n".encode(),
    ))
    chemin = "/upload?adjust=true" if adjust else "/upload"
    rep, erreur = None, ""
    for essai in (1, 2):
        try:
            requete = urllib.request.Request(
                POSTIZ_API_URL + chemin, data=corps, method="POST",
                headers={"Authorization": POSTIZ_API_KEY,
                         "Content-Type": f"multipart/form-data; boundary={limite}"})
            rep = _postiz_requete(requete)
            break
        except Exception as exc:
            erreur = f"{type(exc).__name__}: {str(exc)[:180]}"
            if essai == 2:
                raise RuntimeError(f"upload postiz : {erreur}")
            time.sleep(3)
    if not rep.get("path"):
        raise RuntimeError(f"upload postiz : reponse sans path ({str(rep)[:180]})")
    if not adjust:
        return rep
    statut = ""  # video : attendre la fin du traitement par Postiz
    fin = time.monotonic() + 180
    while time.monotonic() < fin:
        time.sleep(10)
        try:
            requete = urllib.request.Request(f"{POSTIZ_API_URL}/media/{rep.get('id')}",
                                             headers={"Authorization": POSTIZ_API_KEY})
            etat = _postiz_requete(requete, timeout=30)
            statut = str(etat.get("status", "")).lower() if isinstance(etat, dict) else ""
            if "ready" in statut:
                break
        except urllib.error.HTTPError as exc:
            if exc.code == 404:  # endpoint d etat absent de l API : on ne bloque pas
                statut = "endpoint inconnu"
                break
        except Exception:
            pass
    else:
        statut = "timeout"
    if statut != "ready":
        print(f"[postiz] {fichier.name} : statut apres attente = {statut}", flush=True)
    return rep


async def _envoyer_postiz(fichier: Path, adjust: bool = False) -> dict:
    """Renvoie url_postiz/id_postiz (et avertissement_postiz en cas d echec). Ne leve jamais."""
    if not _postiz_actif():
        return {"url_postiz": None, "id_postiz": None,
                "avertissement_postiz": "POSTIZ_API_KEY non configurée"}
    try:
        rep = await asyncio.to_thread(_envoyer_postiz_sync, fichier, adjust)
        return {"url_postiz": rep.get("path"), "id_postiz": rep.get("id"), "avertissement_postiz": None}
    except Exception as exc:
        print(f"[postiz] echec envoi {fichier.name} : {exc}", flush=True)
        return {"url_postiz": None, "id_postiz": None, "avertissement_postiz": str(exc)[:200]}


@mcp.tool()
async def envoyer_vers_postiz(url: str) -> dict:
    """Envoie vers Postiz Cloud un média déjà produit par ce serveur et renvoie url_postiz + id_postiz.

    Args:
        url: URL publique du média sur ce serveur, ex. https://mcp-images.renauddekpon.store/media/renel-20261107-131238-975906.mp4
    """
    nom = Path(urllib.parse.urlparse(url).path).name
    fichier = IMAGES_DIR / nom
    if nom.startswith(".") or fichier.suffix.lower() not in (*IMG_EXT, ".mp4"):
        return {"ok": False, "erreur": "URL hors du dossier média du serveur ou type non pris en charge"}
    if not fichier.is_file():
        return {"ok": False,
                "erreur": f"fichier introuvable (peut-être supprimé après {RETENTION_DAYS} jours) : {nom}"}
    res = {"ok": True, "fichier": nom}
    res.update(await _envoyer_postiz(fichier, adjust=fichier.suffix.lower() == ".mp4"))
    return res


@mcp.tool()
async def generer_image(prompt: str, format: str = "carre", qualite: str = "medium") -> dict:
    """Génère une image avec Hermes (GPT-Image-2 via l'abonnement ChatGPT) et renvoie son URL publique.

    Args:
        prompt: description visuelle précise (sujet, style, couleurs). Éviter le texte dans l'image,
                les personnalités réelles et les logos de marques.
        format: "carre" (Threads), "paysage" (Facebook) ou "portrait".
        qualite: "low", "medium" ou "high" (high consomme davantage le quota).
    """
    fmt = FORMATS.get(format.lower().replace("é", "e"))
    if not fmt:
        return {"ok": False, "erreur": f"format inconnu : {format} (carre | paysage | portrait)"}
    if qualite not in ("low", "medium", "high"):
        qualite = "medium"

    async with _lock:
        used = _read_counter()["count"]
        if used >= DAILY_LIMIT:
            return {"ok": False, "erreur": f"Quota du jour atteint ({used}/{DAILY_LIMIT}). Utiliser Unsplash."}

        _cleanup_old()
        stem = IMAGES_DIR / f"renel-{dt.datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
        target = stem.with_suffix(".png")
        aspect, label = fmt
        query = (
            "Utilise ton outil de génération d'images (image_generate) pour créer UNE seule image.\n"
            f"Format / aspect_ratio : {aspect} ({label}). Qualité : {qualite}.\n"
            f"Description : {prompt}\n"
            "Contraintes : aucun texte ni lettre dans l'image, aucun logo de marque, aucune personnalité réelle.\n"
            "Réponds uniquement par OK suivi du chemin complet du fichier image obtenu, ou ERREUR suivi de la raison."
        )
        code, output = await _run_hermes(query)

        found: Path | None = None
        for ext in IMG_EXT:  # Hermes a pu garder l'extension d'origine
            cand = stem.with_suffix(ext)
            if cand.is_file() and _is_image(cand):
                found = cand
                break
        if not found:
            found = _fallback_from_output(output, stem)
        if not found:
            return {"ok": False, "erreur": "Aucune image produite", "code_hermes": code,
                    "sortie_hermes": output[-1500:]}

        os.chmod(found, 0o644)
        count = _bump_counter()
        res = {"ok": True, "url": f"{PUBLIC_BASE_URL}/{found.name}",
               "fichier": found.name, "quota_jour": f"{count}/{DAILY_LIMIT}"}
        res.update(await _envoyer_postiz(found))
        return res

# Prononciation : sigles et symboles que Piper lit mal
_PRONONCIATION = [
    (r"\bIA\b", "I.A."), (r"\bSEO\b", "S.E.O."), (r"\bSEA\b", "S.E.A."), (r"\bPME\b", "P.M.E."),
    (r"\bTPE\b", "T.P.E."), (r"\bGEO\b", "G.E.O."), (r"\bAPI\b", "A.P.I."), (r"\bCRM\b", "C.R.M."),
    (r"\bRENEL\b", "Rénel"), (r"%", " pour cent"), (r"&", " et "), (r"\s*·\s*", ", "),
    (r"\b(\d{2}) (\d{2}) (\d{2}) (\d{2}) (\d{2})\b", r"\1, \2, \3, \4, \5"),
]

def _pour_la_voix(texte: str) -> str:
    for motif, remplacement in _PRONONCIATION:
        texte = re.sub(motif, remplacement, texte)
    return texte.strip()

def _duree_wav(path: Path) -> float:
    with wave.open(str(path)) as w:
        return w.getnframes() / float(w.getframerate())

def _eleven_actif() -> bool:
    return bool(ELEVENLABS_API_KEY and ELEVENLABS_VOICE_IDS)

def _eleven_voix(texte: str, voice_id: str, sortie: Path) -> list[dict]:
    """ElevenLabs with-timestamps -> WAV mono 22050 Hz + temps début/fin de chaque mot.
    Les erreurs ne citent jamais la clé : seulement HTTP <code>, timeout ou réseau."""
    corps = {"text": texte, "model_id": ELEVENLABS_MODEL}
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{urllib.parse.quote(voice_id, safe='')}/with-timestamps?output_format=pcm_22050",
        json.dumps(corps).encode(), method="POST",
        headers={"xi-api-key": ELEVENLABS_API_KEY, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            rep = json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}") from None
    except TimeoutError:
        raise RuntimeError("timeout") from None
    except urllib.error.URLError as e:
        raise RuntimeError("timeout" if isinstance(e.reason, TimeoutError) else "réseau") from None
    pcm = base64.b64decode(rep.get("audio_base64", ""))
    if len(pcm) < 2:
        raise RuntimeError("réponse vide")
    with wave.open(str(sortie), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050)
        w.writeframes(pcm[: len(pcm) // 2 * 2])
    al = rep.get("alignment") or {}
    cars = al.get("characters") or []
    deb = al.get("character_start_times_seconds") or []
    fin = al.get("character_end_times_seconds") or []
    mots, courant, t0, t1 = [], "", None, None
    for c, d, f in zip(cars, deb, fin):
        if c.isspace():
            if courant:
                mots.append({"m": courant, "d": round(t0, 3), "f": round(t1, 3)})
                courant, t0, t1 = "", None, None
        else:
            if not courant:
                t0 = d
            courant += c
            t1 = f
    if courant:
        mots.append({"m": courant, "d": round(t0, 3), "f": round(t1, 3)})
    return mots

async def _synthese(texte: str, voix: str, sortie: Path, moteur: str = "piper") -> list[dict] | None:
    if moteur == "elevenlabs":
        return await asyncio.to_thread(_eleven_voix, texte, voix, sortie)
    proc = await asyncio.create_subprocess_exec(
        PIPER_PYTHON, "-m", "piper", "--data-dir", PIPER_DATA_DIR, "-m", voix, "-f", str(sortie), "--", _pour_la_voix(texte),
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
    )
    out, _ = await asyncio.wait_for(proc.communicate(), timeout=120)
    if proc.returncode != 0 or not sortie.is_file():
        raise RuntimeError(f"Piper a échoué ({voix}) : {out.decode('utf-8', 'replace')[-500:]}")
    return None

def _temps_forts(piste: str) -> list[float]:
    """Temps forts d'une piste (aubioonset), détectés une fois et mis en cache en JSON à côté du fichier."""
    dossier = Path(REMOTION_DIR) / "public"
    fichier = dossier / piste
    cache = fichier.with_suffix(".mp3.json")
    if cache.is_file():
        try:
            return json.loads(cache.read_text()).get("beats", [])
        except Exception:
            pass
    if not shutil.which("aubioonset"):
        return []
    try:
        out = subprocess.run(["aubioonset", "-i", str(fichier)], capture_output=True, text=True, timeout=120)
        beats = sorted(round(float(l.split()[0]), 3) for l in out.stdout.splitlines() if l and l[0].isdigit())
        cache.write_text(json.dumps({"beats": beats}))
        print(f"[video] temps forts {piste} : {len(beats)}", flush=True)
        return beats
    except Exception as exc:
        print(f"[video] temps forts indisponibles pour {piste} : {exc}", flush=True)
        return []


# ------------------------------------------------- rendu video asynchrone (jobs)
JOBS_DIR = DATA_DIR / "jobs"
JOBS_DIR.mkdir(parents=True, exist_ok=True)
JOB_RETENTION_DAYS = 7
REMOTION_CONCURRENCY = os.environ.get("REMOTION_CONCURRENCY", "1")
_CHAMPS_JOB = ("statut", "progression", "url", "url_postiz", "id_postiz", "erreur")

def _job_path(job_id: str) -> Path:
    return JOBS_DIR / f"{job_id}.json"

def _job_write(job_id: str, **maj) -> None:
    data = _charger(_job_path(job_id), {})
    data.update(maj)
    _sauver(_job_path(job_id), data)

def _job_read(job_id: str) -> dict | None:
    if not re.fullmatch(r"[0-9a-f]{12}", job_id or ""):
        return None
    return _charger(_job_path(job_id), None)

def _jobs_cleanup_old() -> None:
    limite = time.time() - JOB_RETENTION_DAYS * 86400
    for f in JOBS_DIR.glob("*.json"):
        try:
            if f.stat().st_mtime < limite:
                f.unlink()
        except OSError:
            pass

def _jobs_reset_orphans() -> None:
    """Au demarrage du service : un job reste en_file/en_cours a perdu son rendu (processus interrompu)."""
    for f in JOBS_DIR.glob("*.json"):
        data = _charger(f, None)
        if data and data.get("statut") in ("en_file", "en_cours"):
            data["statut"] = "echec"
            data["erreur"] = "Service redemarre pendant le rendu"
            _sauver(f, data)

def _refund_video_quota() -> None:
    """Quota reserve au lancement du job ; rendu en cas d'echec du rendu ou de l'envoi Postiz."""
    data = _read_counter()
    if data.get("videos", 0) > 0:
        data["videos"] -= 1
        COUNTER_FILE.write_text(json.dumps(data))

_jobs_reset_orphans()
_jobs_cleanup_old()


async def _executer_rendu(job_id: str, props: dict, piste: str, moteur_voix: str,
                           textes_voix: list[str], stem: Path, target: Path, compo: str) -> dict:
    """Corps du rendu video (voix off puis Remotion puis Postiz), execute en arriere-plan.
    Met a jour le job (data/jobs/<job_id>.json) au fil de l'eau ; rend le quota consomme en cas d'echec."""
    _job_write(job_id, statut="en_file", progression=0)
    props_file = stem.with_suffix(".json")
    dossier_voix = Path(REMOTION_DIR) / "public" / "voix" / stem.name
    voix_choisie = ""
    async with _video_lock:
        _job_write(job_id, statut="en_cours", progression=10)
        moteurs = []
        if _eleven_actif() and moteur_voix in ("auto", "elevenlabs"):
            moteurs.append(("elevenlabs", random.choice(ELEVENLABS_VOICE_IDS)))
        if PIPER_PYTHON and moteur_voix in ("auto", "piper"):
            moteurs.append(("piper", random.choice(PIPER_VOICES)))
        if moteurs:
            segments, raison_secours, derniere = None, "", None
            for moteur, voix in moteurs:
                dossier_voix.mkdir(parents=True, exist_ok=True)
                try:
                    segs = []
                    for i, t in enumerate(textes_voix):
                        f = dossier_voix / f"{i:02d}.wav"
                        mots_seg = await _synthese(t, voix, f, moteur)
                        seg = {"src": f"voix/{stem.name}/{f.name}", "duree": round(_duree_wav(f), 3)}
                        if mots_seg:
                            seg["mots"] = mots_seg
                        segs.append(seg)
                    segments = segs
                    voix_choisie = voix if moteur == "piper" and not raison_secours else (
                        f"piper (secours : {raison_secours})" if moteur == "piper" else "elevenlabs")
                    break
                except Exception as exc:
                    derniere = exc
                    shutil.rmtree(dossier_voix, ignore_errors=True)
                    if moteur == "elevenlabs":
                        raison_secours = str(exc)[:120]
            if segments:
                props["voix"] = {"intro": segments[0], "points": segments[1:-1], "outro": segments[-1]}
            elif not piste:
                _refund_video_quota()
                erreur = f"Voix off impossible et pas de musique : rendu refuse. {derniere}"
                _job_write(job_id, statut="echec", progression=100, erreur=erreur)
                return {"ok": False, "erreur": erreur}
        _job_write(job_id, progression=25)
        props_file.write_text(json.dumps(props, ensure_ascii=False))
        args = ["npx", "remotion", "render", "src/index.ts", compo, str(target),
                f"--props={props_file}", "--codec=h264", "--crf=23", f"--concurrency={REMOTION_CONCURRENCY}"]
        if REMOTION_BROWSER:
            args.append(f"--browser-executable={REMOTION_BROWSER}")
        proc = await asyncio.create_subprocess_exec(
            *args, cwd=REMOTION_DIR,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        )
        _job_write(job_id, progression=35)
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), timeout=VIDEO_TIMEOUT_S)
        except asyncio.TimeoutError:
            proc.kill()
            props_file.unlink(missing_ok=True)
            shutil.rmtree(dossier_voix, ignore_errors=True)
            _refund_video_quota()
            erreur = f"Rendu trop long (> {VIDEO_TIMEOUT_S}s)"
            _job_write(job_id, statut="echec", progression=100, erreur=erreur)
            return {"ok": False, "erreur": erreur}
        props_file.unlink(missing_ok=True)
        shutil.rmtree(dossier_voix, ignore_errors=True)
        if proc.returncode != 0 or not target.is_file():
            _refund_video_quota()
            erreur = "Echec du rendu"
            _job_write(job_id, statut="echec", progression=100, erreur=erreur)
            return {"ok": False, "erreur": erreur, "sortie": out.decode("utf-8", "replace")[-1500:]}
        os.chmod(target, 0o644)
        _job_write(job_id, progression=85)
        res = {"ok": True, "url": f"{PUBLIC_BASE_URL}/{target.name}", "fichier": target.name,
               "taille_mo": round(target.stat().st_size / 1e6, 1), "musique": piste or "aucune",
               "voix": voix_choisie or "aucune"}
        postiz = await _envoyer_postiz(target, adjust=True)
        res.update(postiz)
        if postiz.get("avertissement_postiz"):
            _refund_video_quota()
        _job_write(job_id, statut="termine", progression=100, url=res["url"],
                   url_postiz=postiz.get("url_postiz"), id_postiz=postiz.get("id_postiz"),
                   erreur=postiz.get("avertissement_postiz"))
        return res


@mcp.tool()
async def rendre_video(
    surtitre: str,
    titre: str,
    points: list[str],
    conclusion: str,
    cta: str = "Lien en commentaire",
    mots_cles: str = "",
    format: str = "carre",
    voix_fin: str = "",
    sous_titres: str = "auto",
    moteur_voix: str = "auto",
    attendre: bool = False,
) -> dict:
    """Lance le rendu d'une video de motion design RENEL (Remotion, ~13 a 20 s, musique de fond, photo de
    Silvere en badge) en arriere-plan et renvoie tout de suite job_id/statut/duree_estimee_s ; suivre avec
    etat_video(job_id). Refuse le rendu s'il n'y a aucune musique disponible (jamais de video muette).

    Args:
        surtitre: etiquette courte en haut (30 caracteres max), ex. "Actu IA", "Astuce SEO".
        titre: accroche principale (90 caracteres max).
        points: 2 a 4 phrases courtes (130 caracteres max chacune), une par ecran.
        conclusion: phrase de fin (70 caracteres max).
        cta: texte du bouton de fin (40 caracteres max), adapte au sujet : "Lien en commentaire" (actu, outil),
             "WhatsApp : 01 97 70 53 78" (offre uniquement).
        mots_cles: mots du titre a surligner en orange, separes par des espaces.
        format: "carre" (1080x1080, Facebook + Threads) ou "vertical" (1080x1920, Reels/Stories).
        voix_fin: phrase lue par la voix off sur l'ecran de fin (sinon : la conclusion), ex. "Le lien est en premier commentaire."
        moteur_voix: "auto" (ElevenLabs si configure, sinon ou en cas d'erreur Piper), "elevenlabs" (sans secours, pour les tests) ou "piper".
        sous_titres: "auto" (actives en vertical, desactives en carre), "oui" ou "non" -- sous-titres animes mot a mot.
        attendre: si True et que le rendu se termine en moins de 90 s, renvoie directement le resultat final
                  (comme avant cette version) ; sinon (par defaut), renvoie tout de suite le job_id.
    """
    if not REMOTION_DIR:
        return {"ok": False, "erreur": "Rendu video desactive (REMOTION_DIR non defini)."}
    moteur_voix = moteur_voix.lower().strip()
    if moteur_voix not in ("auto", "elevenlabs", "piper"):
        return {"ok": False, "erreur": "moteur_voix inconnu (auto | elevenlabs | piper)"}
    if moteur_voix == "elevenlabs" and not _eleven_actif():
        return {"ok": False, "erreur": "ElevenLabs non configure (ELEVENLABS_API_KEY / ELEVENLABS_VOICE_IDS vides)."}
    if moteur_voix == "piper" and not PIPER_PYTHON:
        return {"ok": False, "erreur": "Piper non configure (PIPER_PYTHON vide)."}
    if sous_titres.lower().strip() not in ("auto", "oui", "non"):
        return {"ok": False, "erreur": "sous_titres inconnu (auto | oui | non)"}
    st = {"auto": None, "oui": True, "non": False}[sous_titres.lower().strip()]
    sousTitres = (format.lower() == "vertical") if st is None else st
    sfx_ok = all((Path(REMOTION_DIR) / "public" / "sfx" / f"{n}.wav").is_file()
                 for n in ("whoosh-court", "whoosh-long", "pop", "clic", "impact", "scintillement"))
    compo = {"carre": "PostRenel", "vertical": "PostRenelVertical"}.get(format.lower())
    if not compo:
        return {"ok": False, "erreur": "format inconnu (carre | vertical)"}
    if not 2 <= len(points) <= 4:
        return {"ok": False, "erreur": "Il faut entre 2 et 4 points."}
    # Regle RENEL : jamais de video muette. On choisit un morceau au hasard dans public/musique/.
    pistes = sorted(p.name for p in (Path(REMOTION_DIR) / "public" / "musique").glob("*.mp3")
                    if not p.name.startswith("test-"))
    if not PIPER_PYTHON and not _eleven_actif() and not pistes:
        return {"ok": False, "erreur": "Ni voix off ni musique disponibles : rendu refuse (pas de video muette). Publier avec une image."}
    piste = random.choice(pistes) if pistes else ""
    props = {
        "surtitre": surtitre, "titre": titre, "motsCles": mots_cles, "points": points,
        "conclusion": conclusion, "cta": cta, "site": "renauddekpon.store",
        "auteurNom": "Silvere Dekpon", "auteurRole": "Fondateur . RENEL",
        "musique": f"musique/{piste}" if piste else "", "volumeMusique": 0.35, "voix": None,
        "format": format.lower(), "sousTitres": sousTitres, "sfx": sfx_ok,
        "beats": _temps_forts(f"musique/{piste}") if piste else [],
    }

    used = _read_counter()["videos"]
    if used >= VIDEO_DAILY_LIMIT:
        return {"ok": False, "erreur": f"Quota video du jour atteint ({used}/{VIDEO_DAILY_LIMIT})."}
    _bump_counter("videos")  # quota reserve immediatement ; rembourse en cas d'echec rendu/Postiz

    _cleanup_old()
    _jobs_cleanup_old()
    stem = IMAGES_DIR / f"renel-{dt.datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
    target = stem.with_suffix(".mp4")
    textes_voix = [titre, *points, voix_fin or conclusion]
    job_id = uuid.uuid4().hex[:12]
    _job_write(job_id, statut="en_file", progression=0, url=None,
               url_postiz=None, id_postiz=None, erreur=None, cree=time.time())
    duree_estimee_s = 150 if format.lower() == "vertical" else 120

    tache = asyncio.create_task(_executer_rendu(job_id, props, piste, moteur_voix, textes_voix, stem, target, compo))

    if attendre:
        try:
            return await asyncio.wait_for(asyncio.shield(tache), timeout=90)
        except asyncio.TimeoutError:
            pass
    job = _job_read(job_id) or {}
    return {"job_id": job_id, "statut": job.get("statut", "en_file"), "duree_estimee_s": duree_estimee_s}


@mcp.tool()
async def etat_video(job_id: str) -> dict:
    """Renvoie l'etat d'un rendu video lance par rendre_video : statut (en_file|en_cours|termine|echec),
    progression (0-100), url, url_postiz, id_postiz, erreur. Les jobs sont purges apres 7 jours.

    Args:
        job_id: identifiant renvoye par rendre_video.
    """
    job = _job_read(job_id)
    if not job:
        return {"ok": False, "erreur": "job_id inconnu ou expire (purge apres 7 jours)."}
    return {"ok": True, "job_id": job_id, **{k: job.get(k) for k in _CHAMPS_JOB}}

@mcp.tool()
async def etat_service() -> dict:
    """Diagnostic : Hermes trouvé, dossier d'images accessible en écriture, quota utilisé aujourd'hui."""
    hermes_path = shutil.which(HERMES_BIN) or (HERMES_BIN if Path(HERMES_BIN).is_file() else None)
    return {
        "hermes": hermes_path or "INTROUVABLE",
        "dossier_images": str(IMAGES_DIR),
        "ecriture_ok": os.access(IMAGES_DIR, os.W_OK),
        "url_publique": PUBLIC_BASE_URL,
        "quota_jour": f"{_read_counter()['count']}/{DAILY_LIMIT}",
        "videos": "activé" if REMOTION_DIR else "désactivé",
        "voix_off": ", ".join(PIPER_VOICES) if PIPER_PYTHON else "désactivée",
        "voix_principale": "elevenlabs" if _eleven_actif() else ("piper" if PIPER_PYTHON else "aucune"),
        "commentaires_facebook": "configuré" if (META_PAGE_TOKEN and META_PAGE_ID) else "non configuré",
        "postiz_cloud": "configuré" if POSTIZ_API_KEY else "non configuré",
        "quota_videos_jour": f"{_read_counter()['videos']}/{VIDEO_DAILY_LIMIT}",
    }

if __name__ == "__main__":
    mcp.run(transport="streamable-http")
