#!/usr/bin/env python3
"""Statistiques d'utilisation du site, lues chez GoatCounter, pour la section « Statistiques d'utilisation ».

Écrit data/stats.json :
- les visites jour par jour sur 90 jours (dont celles de l'application installée, chemin /app/) ;
- pour 7, 30 et 90 jours : visites, part de l'application, aperçus et traces GPX par parcours, rubriques vues,
  clics « S'inscrire » des cyclosportives, provenance des visiteurs et appareils.

Usage, avec une clé d'API GoatCounter qui a le droit « lire les statistiques » :
    GOATCOUNTER_TOKEN=… python3 tools/statistiques.py
Le robot .github/workflows/statistiques.yml le lance chaque matin, la clé étant un secret du dépôt.
Pour essayer la section sans données : python3 tools/statistiques.py --exemple FICHIER (données inventées,
marquées comme telles sur la page).
"""
import argparse
import datetime
import json
import os
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

SITE = os.environ.get("GOATCOUNTER_URL", "https://ccqf31.goatcounter.com")
SORTIE = Path(__file__).resolve().parent.parent / "data" / "stats.json"
TZ = ZoneInfo("Europe/Paris")
JOURS = 90                 # historique des visites jour par jour
PERIODES = (7, 30, 90)     # choix proposés sur la page
TOP = 8                    # lignes par classement ; le reste est regroupé dans « Autres »

# Tailles d'écran de GoatCounter → appareils
APPAREILS = {"Phones": "Téléphone", "Large phones, small tablets": "Grand téléphone, petite tablette",
             "Tablets and small laptops": "Tablette, petit portable", "Computer monitors": "Ordinateur",
             "Computer monitors larger than HD": "Ordinateur", "(unknown)": "Inconnu", "": "Inconnu"}


def api(chemin, **params):
    """Appel à l'API GoatCounter (4 requêtes par seconde au plus)."""
    url = f"{SITE}/api/v0/{chemin}?" + urllib.parse.urlencode(params, doseq=True)
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + os.environ["GOATCOUNTER_TOKEN"],
                                               "Content-Type": "application/json",
                                               "User-Agent": "cyclo-quint-fonsegrives-site"})
    for essai in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as rep:
                time.sleep(0.3)
                return json.loads(rep.read())
        except urllib.error.HTTPError as err:
            if err.code == 429 and essai < 3:
                time.sleep(2 * (essai + 1))
                continue
            # Message de GoatCounter (jamais la clé, qui n'est que dans l'en-tête)
            detail = err.read().decode("utf-8", "replace")[:500]
            raise SystemExit(f"GoatCounter a répondu {err.code} pour {chemin} ({urllib.parse.urlencode(params, doseq=True)[:200]}) : {detail}")


def provenance(nom):
    """Nom lisible d'un site de provenance."""
    n = (nom or "").lower()
    for cle, joli in (("whatsapp", "WhatsApp"), ("facebook", "Facebook"), ("instagram", "Instagram"),
                      ("google", "Google"), ("bing", "Bing"), ("qwant", "Qwant"), ("strava", "Strava"),
                      ("openrunner", "OpenRunner"), ("garmin", "Garmin")):
        if cle in n:
            return joli
    return nom if nom and nom not in ("(no data)", "(unknown)") else "Accès direct, favori ou application"


def classement(compte):
    """{nom: n} → [[nom, n], …] du plus grand au plus petit, la fin regroupée dans « Autres »."""
    rangs = sorted(((k, v) for k, v in compte.items() if v > 0), key=lambda kv: (-kv[1], kv[0]))
    if len(rangs) > TOP:
        rangs = rangs[:TOP - 1] + [("Autres", sum(v for _, v in rangs[TOP - 1:]))]
    return [[k, v] for k, v in rangs]


def lire(maintenant):
    """Statistiques des 90 derniers jours, depuis GoatCounter."""
    fin = maintenant.astimezone(datetime.timezone.utc).replace(minute=0, second=0, microsecond=0) + datetime.timedelta(hours=1)
    debut_jour = (maintenant - datetime.timedelta(days=JOURS - 1)).date()
    iso = lambda d: d.strftime("%Y-%m-%dT%H:%M:%SZ")
    debut = datetime.datetime.combine(debut_jour, datetime.time(), TZ).astimezone(datetime.timezone.utc)

    # Pages et événements, avec leurs visites jour par jour (pagination : exclure ceux déjà lus)
    hits, lus = [], []
    while True:
        rep = api("stats/hits", start=iso(debut), end=iso(fin), limit=100, **({"exclude_paths": lus} if lus else {}))
        hits += rep.get("hits") or []
        lus = [h["path_id"] for h in hits]
        if not rep.get("more"):
            break

    jours = [(debut_jour + datetime.timedelta(days=i)).isoformat() for i in range(JOURS)]
    pages_vues = [h["path_id"] for h in hits if not h.get("event")]   # les visites, sans les gestes
    visites = {j: [0, 0] for j in jours}         # jour → [visites, dont application]
    gestes = []                                  # (chemin, titre, {jour: n})
    for h in hits:
        par_jour = {s["day"]: s.get("daily") or 0 for s in h.get("stats") or []}
        if h.get("event"):
            gestes.append((h["path"], h.get("title") or "", par_jour))
        else:
            for j, n in par_jour.items():
                if j in visites:
                    visites[j][0] += n
                    if h["path"].startswith("/app"):
                        visites[j][1] += n

    # Nom de chaque parcours, d'après le titre de son aperçu (le GPX n'a que le texte du bouton)
    noms = {chemin.split("/", 1)[1]: titre for chemin, titre, _ in gestes if chemin.startswith("apercu/") and titre}

    periodes = {}
    for nb in PERIODES:
        depuis = jours[-nb]
        somme = lambda par_jour: sum(n for j, n in par_jour.items() if j >= depuis)
        groupes = {}
        for chemin, titre, par_jour in gestes:
            genre, _, nom = chemin.partition("/")
            n = somme(par_jour)
            if n:
                cle = noms.get(nom, titre) if genre in ("apercu", "gpx") else nom
                groupes.setdefault(genre, {}).setdefault(cle, 0)
                groupes[genre][cle] += n
        debut_p = datetime.datetime.combine(datetime.date.fromisoformat(depuis), datetime.time(), TZ).astimezone(datetime.timezone.utc)
        refs, tailles = {}, {}
        # Provenance et appareils des visites seulement : les gestes n'ont ni provenance ni taille d'écran
        def par(page):
            try:
                return api(f"stats/{page}", start=iso(debut_p), end=iso(fin), limit=20,
                           **({"include_paths": pages_vues} if pages_vues else {})).get("stats") or []
            except SystemExit as err:      # filtre refusé : sans filtre plutôt que rien
                print(f"Attention : {err}")
                return api(f"stats/{page}", start=iso(debut_p), end=iso(fin), limit=20).get("stats") or []
        for s in par("toprefs"):
            nom = provenance(s.get("name"))
            if "ccqf31.github.io" not in nom:
                refs[nom] = refs.get(nom, 0) + (s.get("count") or 0)
        for s in par("sizes"):
            nom = APPAREILS.get(s.get("name") or "", s.get("name"))
            tailles[nom] = tailles.get(nom, 0) + (s.get("count") or 0)
        periodes[str(nb)] = {
            "visites": sum(v[0] for j, v in visites.items() if j >= depuis),
            "app": sum(v[1] for j, v in visites.items() if j >= depuis),
            "apercus": classement(groupes.get("apercu", {})),
            "gpx": classement(groupes.get("gpx", {})),
            "rubriques": classement(groupes.get("rubrique", {})),
            "inscriptions": classement(groupes.get("inscription", {})),
            "provenance": classement(refs),
            "appareils": classement(tailles),
        }
    return {"jours": [[j, *visites[j]] for j in jours], "periodes": periodes}


def exemple(maintenant):
    """Données inventées pour essayer la section (marquées « exemple » : la page l'affiche)."""
    hasard = random.Random(31130)
    jours = [(maintenant.date() - datetime.timedelta(days=JOURS - 1 - i)) for i in range(JOURS)]
    serie = []
    for j in jours:
        base = 4 + 5 * (j.weekday() in (2, 5, 6)) + hasard.randint(0, 4)
        serie.append([j.isoformat(), base, round(base * hasard.uniform(0.15, 0.45))])
    periodes = {}
    for nb in PERIODES:
        f = nb / 30
        periodes[str(nb)] = {
            "visites": sum(v[1] for v in serie[-nb:]), "app": sum(v[2] for v in serie[-nb:]),
            "apercus": [[t, max(1, round(n * f))] for t, n in (("Parcours 005 AH · Montbrun-Montesquieur", 21),
                        ("Parcours 126 AH · Vaux", 14), ("La Lapébie · Eth Gran Camin", 11), ("L’Ariégeoise", 8),
                        ("Parcours 001 H · Gardouch", 6), ("La Lapébie · Eth Camino", 4))],
            "gpx": [[t, max(1, round(n * f))] for t, n in (("Parcours 005 AH · Montbrun-Montesquieur", 9),
                    ("La Lapébie · Eth Gran Camin", 6), ("Parcours 126 AH · Vaux", 4), ("L’Ariégeoise", 2))],
            "rubriques": [[t, max(1, round(n * f))] for t, n in (("sorties", 92), ("calendrier", 70), ("meteo", 61),
                          ("parcours", 38), ("cyclosportive", 27), ("tour", 19), ("adhesion", 12), ("photos", 9))],
            "inscriptions": [["la-lapebie", max(1, round(5 * f))], ["l-ariegeoise", max(1, round(3 * f))]],
            "provenance": [[t, max(1, round(n * f))] for t, n in (("WhatsApp", 64), ("Accès direct, favori ou application", 41),
                           ("Facebook", 12), ("Google", 9))],
            "appareils": [[t, max(1, round(n * f))] for t, n in (("Téléphone", 101), ("Ordinateur", 19),
                          ("Tablette, petit portable", 6))],
        }
    return {"exemple": True, "jours": serie, "periodes": periodes}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--exemple", metavar="FICHIER", help="écrit des données inventées dans FICHIER (essais de la page)")
    args = parser.parse_args()
    maintenant = datetime.datetime.now(TZ)
    if args.exemple:
        donnees, sortie = exemple(maintenant), Path(args.exemple)
    else:
        if not os.environ.get("GOATCOUNTER_TOKEN"):
            raise SystemExit("Clé d'API GoatCounter absente (variable GOATCOUNTER_TOKEN).")
        donnees, sortie = lire(maintenant), SORTIE
    donnees = {"generated": maintenant.strftime("%Y-%m-%dT%H:%M"), **donnees}
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(json.dumps(donnees, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    p = donnees["periodes"]["30"]
    print(f"{sortie.name} : {p['visites']} visite(s) sur 30 jours, dont {p['app']} depuis l'application.")


if __name__ == "__main__":
    main()
