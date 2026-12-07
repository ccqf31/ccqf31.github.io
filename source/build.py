#!/usr/bin/env python3
"""Assemble le site à partir de source/template.html : index.html, manifest.webmanifest et sw.js.

Usage (depuis la racine du dépôt) :
    python3 source/build.py
    python3 source/build.py --apercu FICHIER.html   # en plus, une copie autonome avec les photos intégrées

Le logo, la photo du maillot, l'icône et les logos Android/Apple sont intégrés directement dans
index.html : la page s'affiche d'un seul tenant. Le dernier état du calendrier (data/sorties.json)
y est aussi intégré, en secours : au chargement, la page relit data/sorties.json.
"""
import argparse
import base64
import html
import io
import json
import os
import re
from pathlib import Path

VERSION = "1.13.0"
DATE = "7 décembre 2026"     # date affichée avec la version, dans la section « Application mobile »
# Statistiques de visite GoatCounter (anonymes, sans cookies) : le code du site, « ccqf31 » pour ccqf31.goatcounter.com.
# Vide : pas de statistiques. Jamais dans les copies autonomes (--apercu).
GOATCOUNTER = "ccqf31"

STATS = """<script>
  /* Statistiques de visite (GoatCounter) : anonymes, sans cookies ; l'application installée est comptée à part (/app) */
  window.goatcounter = Object.assign(window.goatcounter || {}, {path: function (p) {
    return (matchMedia("(display-mode: standalone)").matches || navigator.standalone ? "/app" : "") + p;
  }});
</script>
<script data-goatcounter="https://%s.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>
"""

RACINE = Path(__file__).resolve().parent.parent
SOURCE = RACINE / "source"
ASSETS = SOURCE / "assets"
PHOTOS_SOURCE = SOURCE / "photos"   # photos originales : JPEG, PNG ou HEIC d'iPhone (+ legendes.json facultatif)
PHOTOS_WEB = RACINE / "photos"      # versions allégées publiées : grande taille et vignettes (photos/mini/)
FORMATS_PHOTO = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp"}


def b64(chemin):
    return base64.b64encode(chemin.read_bytes()).decode()


def preparer_photos():
    """Allège les photos de source/photos/ pour le web et renvoie la liste affichée par la galerie.

    legendes.json (facultatif) associe un nom de fichier à sa légende : {"sortie-mai.jpg": "Sortie du 12 mai"}.
    Les photos sont affichées dans l'ordre alphabétique des noms de fichiers.
    """
    originaux = sorted(p for p in PHOTOS_SOURCE.glob("*") if p.suffix.lower() in FORMATS_PHOTO) if PHOTOS_SOURCE.exists() else []
    if not originaux:
        return []
    from PIL import Image, ImageOps            # pip install -r source/requirements.txt
    try:
        from pillow_heif import register_heif_opener
        register_heif_opener()                  # photos HEIC d'iPhone
    except ImportError:
        pass
    legendes_f = PHOTOS_SOURCE / "legendes.json"
    legendes = json.loads(legendes_f.read_text(encoding="utf-8")) if legendes_f.exists() else {}
    (PHOTOS_WEB / "mini").mkdir(parents=True, exist_ok=True)
    liste, publies = [], set()
    for original in originaux:
        nom = re.sub(r"[^a-z0-9-]+", "-", original.stem.lower()).strip("-") + ".jpg"
        grande, mini = PHOTOS_WEB / nom, PHOTOS_WEB / "mini" / nom
        if not grande.exists() or grande.stat().st_mtime < original.stat().st_mtime:
            im = ImageOps.exif_transpose(Image.open(original)).convert("RGB")
            im.thumbnail((1600, 1600), Image.LANCZOS)
            im.save(grande, "JPEG", quality=82, optimize=True, progressive=True)
            im.thumbnail((640, 640), Image.LANCZOS)
            im.save(mini, "JPEG", quality=76, optimize=True, progressive=True)
        with Image.open(grande) as g, Image.open(mini) as m:
            liste.append({"f": nom, "w": g.width, "h": g.height, "mw": m.width, "mh": m.height,
                          "l": legendes.get(original.name, "")})
        publies.add(nom)
    for ancien in list(PHOTOS_WEB.glob("*.jpg")) + list((PHOTOS_WEB / "mini").glob("*.jpg")):
        if ancien.name not in publies:          # photo retirée de source/photos/
            ancien.unlink()
    return liste


def galerie_html(photos, differe):
    """Vignettes de la galerie, écrites directement dans la page comme le logo et le maillot."""
    vignettes, chargement = [], ' loading="lazy" decoding="async"' if differe else ""
    for i, p in enumerate(photos):
        etiquette = f"Agrandir la photo : {p['l']}" if p["l"] else f"Agrandir la photo {i + 1}"
        vignettes.append(f'<button type="button" class="ph" data-i="{i}" aria-label="{html.escape(etiquette)}">'
                         f'<img src="{html.escape(p["m"])}" alt="{html.escape(p["l"])}" width="{p["mw"]}" height="{p["mh"]}"'
                         f'{chargement}></button>')
    return "".join(vignettes)


def jpeg_classique(chemin):
    """Réencode une photo en JPEG classique (non progressif), la forme que la visionneuse de l'aperçu affiche."""
    from PIL import Image
    tampon = io.BytesIO()
    with Image.open(chemin) as im:
        im.convert("RGB").save(tampon, "JPEG", quality=80)
    return base64.b64encode(tampon.getvalue()).decode()


JOURS_FR = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MOIS_FR = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre")


def meteo_figee(page):
    """Copie autonome : les visionneuses de fichiers bloquent souvent les appels à Open-Meteo, et la météo
    de la semaine resterait masquée. On y intègre donc les prévisions du moment, comme sur le site."""
    import urllib.request
    m = re.search(r'var METEO_URL="([^"]+)"\+\s*"([^"]+)";', page)
    if not m or "meteo=null,meteoAt=0" not in page:
        return page, ", sans météo"
    try:
        with urllib.request.urlopen(urllib.request.Request(m.group(1) + m.group(2), headers={"User-Agent": "cyclo-quint-fonsegrives-site"}),
                                    timeout=30) as rep:
            prevision = json.loads(rep.read())
    except Exception as err:
        return page, f", sans météo ({err})"
    figee = json.dumps(prevision, separators=(",", ":")).replace("<", "\\u003c")
    return page.replace("meteo=null,meteoAt=0", f"meteo={figee},meteoAt=Date.now()", 1), ", météo du moment intégrée"


def cyclosportives_traces():
    """Aperçus des parcours calculés depuis leurs traces GPX par tools/cyclosportives.py, par lien GPX."""
    f = SOURCE / "cyclosportives-traces.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def slug(texte):
    """« L’Ariégeoise » → « l-ariegeoise » (noms des événements comptés)."""
    import unicodedata
    t = "".join(ch for ch in unicodedata.normalize("NFD", texte.lower()) if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def titre_parcours(c, p):
    """« La Lapébie · Eth Camino », ou seulement « L’Ariégeoise » pour le parcours qui porte le nom de l'épreuve."""
    return c["nom"] if p["nom"] == c["nom"] else f"{c['nom']} · {p['nom']}"


def cyclosportives_js():
    """Données des aperçus pour la page : tracé et profil, titre, date et lieux de départ et d'arrivée."""
    import datetime
    traces, sortie = cyclosportives_traces(), {}
    for c in json.loads((SOURCE / "cyclosportives.json").read_text(encoding="utf-8")):
        d = datetime.date.fromisoformat(c["date"])
        quand = f"{JOURS_FR[d.weekday()]} {1 if d.day == 1 else d.day}{'er' if d.day == 1 else ''} {MOIS_FR[d.month - 1]} {d.year}"
        for p in c["parcours"]:
            lien = p.get("gpx") or p.get("openrunner")
            if lien in traces:   # une clé par parcours : deux parcours peuvent avoir la même trace (Passéjade)
                sortie[titre_parcours(c, p)] = dict(traces[lien], titre=titre_parcours(c, p), quand=f"{quand} · {c['lieu']}",
                                    depart=c["lieu"].split(" (")[0], arrivee=p.get("arrivee"), dp=p["dp"],
                                    gpx=p.get("gpx"), openrunner=p.get("openrunner"))
    return json.dumps(sortie, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def cyclosportives_html():
    """Fiches de la section Cyclosportives, d'après source/cyclosportives.json, dans l'ordre des dates.
    Pour ajouter une cyclosportive : ajouter une entrée au fichier, puis assembler le site.
    Aperçu d'un parcours : d'après sa trace GPX officielle (« gpx ») ou son parcours OpenRunner public
    (« openrunner »), voir tools/cyclosportives.py ; ou sinon
    la page officielle du parcours (« page ») chez l'organisateur, qui montre sa carte et son profil."""
    import datetime
    e = html.escape
    traces = cyclosportives_traces()
    fiches = []
    for c in sorted(json.loads((SOURCE / "cyclosportives.json").read_text(encoding="utf-8")), key=lambda c: c["date"]):
        d = datetime.date.fromisoformat(c["date"])
        quand = f"{JOURS_FR[d.weekday()]} {1 if d.day == 1 else d.day}{'er' if d.day == 1 else ''} {MOIS_FR[d.month - 1]} {d.year}"
        lignes = "".join(
            f'<li><p class="cs-tete"><b>{e(p["nom"])}</b><span class="cs-chiffres">{p["km"]} km · {p["dp"]:,} m D+</span></p>'.replace(f'{p["dp"]:,}', f'{p["dp"]:,}'.replace(",", "\u202f"))
            + (f'<span class="cs-note">{e(p["note"])}</span>' if p.get("note") else "")
            + (f'<button type="button" class="cs-apercu" data-trace="{e(titre_parcours(c, p))}">Aperçu du parcours</button>'
               if (p.get("gpx") or p.get("openrunner")) in traces
               else f'<a class="cs-apercu" href="{e(p["page"])}" target="_blank" rel="noopener">Aperçu du parcours ↗</a>'
               if p.get("page") else "") + "</li>"
            for p in c["parcours"])
        boutons = ((f'<a class="cs-btn primary" href="{e(c["inscription"])}" target="_blank" rel="noopener" data-stat="inscription/{e(slug(c["nom"]))}">S’inscrire ↗</a>'
                    if c.get("inscription") else "")
                   + f'<a class="cs-btn" href="{e(c["site"])}" target="_blank" rel="noopener" data-stat="site/{e(slug(c["nom"]))}">Site officiel ↗</a>')
        fiches.append(
            f'<article class="cs" data-date="{e(c["date"])}">'
            f'<p class="cs-when">{e(quand.capitalize())} · {e(c["lieu"])}</p>'
            f'<h3 class="cs-nom">{e(c["nom"])}</h3>'
            + (f'<p class="cs-edition">{e(c["edition"])}</p>' if c.get("edition") else "")
            + (f'<p class="cs-pres">{e(c["presentation"])}</p>' if c.get("presentation") else "")
            + f'<ul class="cs-parcours">{lignes}</ul><div class="cs-btns">{boutons}</div></article>')
    return "".join(fiches)


def logo_svg(nom):
    chemin = re.search(r'<path d="[^"]+"/>', (ASSETS / f"{nom}.svg").read_text()).group(0)
    return f'<svg viewBox="0 0 24 24" aria-hidden="true">{chemin}</svg>'


# Balises de l'application installable (Android, iPhone) et icônes
APPHEAD = """<link rel="manifest" href="manifest.webmanifest">
<link rel="icon" type="image/png" sizes="32x32" href="icons/favicon-32.png">
<link rel="apple-touch-icon" href="icons/apple-touch-icon.png">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="CCQF">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<meta name="theme-color" content="#007E4E" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0A4E34" media="(prefers-color-scheme: dark)">"""

RESET = """<style>
/* Réinitialisation de base */
html{padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}
body{margin:0}
img{max-width:100%}
[hidden]{display:none!important}
</style>"""

SW_REG = """<script>
if("serviceWorker" in navigator&&(location.protocol==="https:"||location.hostname==="localhost"||location.hostname==="127.0.0.1")){
  navigator.serviceWorker.register("sw.js").catch(function(){});
}
</script>"""

MANIFEST = {
    "id": "./", "name": "CCQF · Cyclo-Club Quint-Fonsegrives", "short_name": "CCQF",
    "description": "Sorties, parcours et calendrier du CCQF, Cyclo-Club Quint-Fonsegrives.",
    "lang": "fr", "dir": "ltr", "start_url": "./index.html", "scope": "./", "display": "standalone",
    "background_color": "#F4F7F5", "theme_color": "#007E4E",
    "icons": [
        {"src": "icons/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": "icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
        {"src": "icons/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
    ],
}

# Service worker : réseau d'abord (le site reste à jour), copie locale si pas de réseau
SW = """/* Service worker du CCQF · Cyclo-Club Quint-Fonsegrives, version %(v)s */
const CACHE = "ccqf-%(v)s";
const SHELL = ["./", "./index.html", "./manifest.webmanifest", "./data/sorties.json",
  "./icons/icon-192.png", "./icons/icon-512.png", "./icons/apple-touch-icon.png"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys().then((keys) =>
    Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key)))));
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET" || new URL(request.url).origin !== self.location.origin) return;
  // Toujours revalider auprès du serveur (GitHub Pages autorise 10 minutes de cache) :
  // une nouvelle version du site s'affiche dès sa publication
  const reseau = request.mode === "navigate" ? fetch(request.url, { cache: "no-cache" }) : fetch(request, { cache: "no-cache" });
  event.respondWith(
    reseau
      .then((response) => {
        const copy = response.clone();
        caches.open(CACHE).then((cache) => cache.put(request, copy));
        return response;
      })
      .catch(() => caches.match(request).then((hit) => hit || caches.match("./index.html")))
  );
});
"""


def code_stats():
    """Code GoatCounter du site (la variable d'environnement CCQF_GOATCOUNTER le remplace, pour les essais)."""
    code = os.environ.get("CCQF_GOATCOUNTER", GOATCOUNTER).strip()
    if code and not re.fullmatch(r"[a-z0-9-]+", code):
        raise SystemExit(f"Code GoatCounter invalide : {code!r}")
    return code


def assembler(photos, differe=True, stats=True):
    modele = (SOURCE / "template.html").read_text(encoding="utf-8")
    donnees = json.loads((RACINE / "data" / "sorties.json").read_text(encoding="utf-8"))
    donnees_js = json.dumps(donnees, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    corps = (modele.replace("__LOGO__", b64(ASSETS / "logo-quint-fonsegrives.png"))
                   .replace("__MAILLOT__", b64(ASSETS / "maillot-ccqf.jpg"))
                   .replace("__ICON__", b64(RACINE / "icons" / "icon-192.png"))
                   .replace("__DATA__", donnees_js)
                   .replace("__GALERIE__", galerie_html(photos, differe))
                   .replace("__CYCLOSPORTIVES__", cyclosportives_html())
                   .replace("__CS_TRACES__", cyclosportives_js())
                   .replace("__PHOTOS__", json.dumps([{k: v for k, v in p.items() if k in ("w", "h", "l", "u")} for p in photos],
                                                     ensure_ascii=False).replace("<", "\\u003c"))
                   .replace("__VERSION__", VERSION).replace("__DATE__", DATE)
                   .replace("__STATS__", STATS % code_stats() if stats and code_stats() else "")
                   .replace("__AUDIENCE__", "<span>Statistiques de visite anonymes, sans cookies (GoatCounter).</span>"
                            if stats and code_stats() else "")
                   .replace("__ANDROID__", logo_svg("android")).replace("__APPLE__", logo_svg("apple")))
    reste = re.findall(r"__[A-Z]+__", re.sub(r"data:[^\"]+", "", corps))
    if reste:
        raise SystemExit(f"Repères non remplacés dans le modèle : {sorted(set(reste))}")

    # Le modèle commence par <title>, les métadonnées et la feuille de style : ils vont dans <head>
    fin_style = corps.index("</style>") + len("</style>")
    tete, contenu = corps[:fin_style], corps[fin_style:]
    tete = tete.replace('<meta name="claude:viewport-fit-sides" content="cover">\n', "")
    tete = re.sub(r'<meta name="theme-color"[^>]*>\n', "", tete)
    return ("<!doctype html>\n<html lang=\"fr\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1, viewport-fit=cover\">\n"
            f"{APPHEAD}\n{tete}{RESET}\n</head>\n<body>\n{contenu.strip()}\n{SW_REG}\n</body>\n</html>\n")


def main():
    parser = argparse.ArgumentParser(description="Assemble le site du CCQF.")
    parser.add_argument("--apercu", help="écrit aussi une copie autonome de la page, photos intégrées, pour la montrer hors ligne")
    args = parser.parse_args()

    photos = preparer_photos()
    en_ligne = [dict(p, m=f"photos/mini/{p['f']}", u=f"photos/{p['f']}") for p in photos]
    page = assembler(en_ligne)
    (RACINE / "index.html").write_text(page, encoding="utf-8")
    (RACINE / "manifest.webmanifest").write_text(json.dumps(MANIFEST, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (RACINE / "sw.js").write_text(SW % {"v": VERSION}, encoding="utf-8")
    print(f"Site assemblé, version {VERSION} : index.html ({len(page.encode()) // 1024} Ko), "
          f"{len(photos)} photo(s), manifest.webmanifest, sw.js")
    if args.apercu:
        # Seules les vignettes sont intégrées : l'agrandissement reprend la vignette, la copie reste légère
        integrees = [dict(p, m="data:image/jpeg;base64," + jpeg_classique(PHOTOS_WEB / "mini" / p["f"]), w=p["mw"], h=p["mh"])
                     for p in photos]
        apercu = assembler(integrees, differe=False, stats=False)
        # Images de la section Tour de France (dossier tour/) intégrées elles aussi dans la copie autonome
        apercu = re.sub(r'src="(tour/[^"]+)"', lambda m: f'src="data:image/{Path(m.group(1)).suffix[1:]};base64,{b64(RACINE / m.group(1))}"', apercu)
        apercu, note = meteo_figee(apercu)
        Path(args.apercu).write_text(apercu, encoding="utf-8")
        print(f"Aperçu autonome : {args.apercu} ({len(apercu.encode()) // 1024} Ko){note}")


if __name__ == "__main__":
    main()
