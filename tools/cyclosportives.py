#!/usr/bin/env python3
"""Calcule l'aperçu des parcours des cyclosportives à partir de leurs traces officielles.

Lit source/cyclosportives.json : chaque parcours qui a un lien « gpx » (trace GPX de l'organisateur) ou
« openrunner » (page route-details d'un parcours OpenRunner public) est téléchargé et réduit à un aperçu
(profil d'altitude, tracé simplifié, principaux villages), au même format que les aperçus des parcours
du club. Le résultat est écrit dans source/cyclosportives-traces.json, que source/build.py intègre à la page.

Cols : ceux qu'OpenRunner donne pour le parcours ; pour une trace GPX, ceux que la fiche du parcours liste
dans « cols » (nom, km annoncé par l'organisateur, altitude officielle facultative), placés au point le plus
haut de la trace à moins de 2 km du kilomètre annoncé.

Traces GPX à télécharger (gpx/cyclo-…) : copie du fichier de l'organisateur pour une trace GPX, fichier écrit
d'après le parcours OpenRunner sinon (avec le lien vers l'original).

Ravitaillements : ceux que l'auteur du parcours OpenRunner a posés (symbole « ravitaillement ») ; pour une trace
GPX, ceux que la fiche liste dans « ravitos » (nom, km du road book). Un ravitaillement qui porte le nom d'un
col est placé au sommet de ce col.

Usage (depuis la racine du dépôt), après avoir ajouté ou changé un lien GPX ou OpenRunner :
    python3 tools/cyclosportives.py
    python3 source/build.py
"""
import json
import math
import re
from pathlib import Path

import maj_calendrier as M     # encodage, simplification du tracé, villages et téléchargement

RACINE = Path(__file__).resolve().parent.parent
EPREUVES = RACINE / "source" / "cyclosportives.json"
TRACES = RACINE / "source" / "cyclosportives-traces.json"
PAS = 100                       # une altitude tous les 100 m, comme les traces OpenRunner
POINT = re.compile(r'<trkpt[^>]*?lat="([-\d.]+)"[^>]*?lon="([-\d.]+)"[^>]*>(.*?)</trkpt>', re.S)
ALTITUDE = re.compile(r"<ele>([-\d.]+)</ele>")


def lire_gpx(texte):
    """Points (latitude, longitude, altitude) d'une trace GPX, lue sans interpréter le XML."""
    points = []
    for la, lo, contenu in POINT.findall(texte):
        alt = ALTITUDE.search(contenu)
        if alt:
            points.append((float(la), float(lo), float(alt.group(1))))
    if len(points) < 2:
        raise ValueError("trace GPX sans points d'altitude")
    return points


def distance(a, b):
    """Distance en mètres entre deux points (latitude, longitude)."""
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def cumuler(points):
    """Distance depuis le départ, en mètres, de chaque point."""
    cumul = [0.0]
    for a, b in zip(points, points[1:]):
        cumul.append(cumul[-1] + distance(a, b))
    return cumul


def col(nom, altitude, km, point):
    """Un col de l'aperçu : [nom, altitude, km depuis le départ, latitude ×1e5, longitude ×1e5]."""
    return [nom, round(altitude), round(km, 1), round(point[0] * 1e5), round(point[1] * 1e5)]


RAVITAILLEMENT_OPENRUNNER = 3   # symbole « Pit stop (refreshments) » des points OpenRunner


def ravito(nom, km, point, annonce=None):
    """Un ravitaillement de l'aperçu : [nom, km depuis le départ, latitude ×1e5, longitude ×1e5, km annoncé].
    Le km annoncé (road book) est celui qu'on affiche ; le premier place le ravitaillement sur le profil."""
    return [nom, round(km, 1), round(point[0] * 1e5), round(point[1] * 1e5), annonce if annonce is not None else round(km)]


def point_au_km(points, cumul, km):
    """Point de la trace à km kilomètres du départ."""
    d, i = km * 1000, 0
    while i < len(cumul) - 2 and cumul[i + 1] < d:
        i += 1
    t = min(1, max(0, (d - cumul[i]) / ((cumul[i + 1] - cumul[i]) or 1)))
    return (points[i][0] + t * (points[i + 1][0] - points[i][0]), points[i][1] + t * (points[i + 1][1] - points[i][1]))


def apercu_gpx(points, nom, cols=(), ravitos=()):
    """Aperçu d'une trace : longueur, montée, profil tous les PAS mètres, tracé simplifié, villages, cols."""
    cumul = cumuler(points)
    longueur = cumul[-1]
    alt, i = [], 0
    for k in range(int(longueur // PAS) + 1):
        d = k * PAS
        while i < len(cumul) - 2 and cumul[i + 1] < d:
            i += 1
        t = (d - cumul[i]) / ((cumul[i + 1] - cumul[i]) or 1)
        alt.append(round(points[i][2] + t * (points[i + 1][2] - points[i][2])))
    reduit = alt[::max(1, -(-len(alt) // M.APERCU_ALTITUDES))]
    pts = M.simplifier([(la, lo) for la, lo, _ in points], M.APERCU_TOLERANCE)
    return {
        "len": round(longueur), "up": sum(max(0, b - a) for a, b in zip(alt, alt[1:])),
        "min": min(alt), "max": max(alt), "st": PAS * max(1, -(-len(alt) // M.APERCU_ALTITUDES)),
        "pe": M.encoder([(v,) for v in reduit]),
        "ps": M.encoder([(round(la * 1e5), round(lo * 1e5)) for la, lo in pts]),
        "vi": M.villages(pts, nom),
        "cols": [col_gpx(points, cumul, c) for c in cols],
        "ravitos": [ravito_gpx(points, cumul, r, cols) for r in ravitos],
    }


def ravito_gpx(points, cumul, r, cols):
    """Ravitaillement du road book : au sommet du col du même nom, sinon au kilomètre annoncé."""
    for c in cols:
        if M.normaliser(c["nom"]) == M.normaliser(r["nom"]):
            sommet = col_gpx(points, cumul, c)
            return ravito(r["nom"], sommet[2], (sommet[3] / 1e5, sommet[4] / 1e5), r["km"])
    return ravito(r["nom"], r["km"], point_au_km(points, cumul, r["km"]), r["km"])


def col_gpx(points, cumul, c):
    """Col annoncé par l'organisateur (nom, km) : le point le plus haut de la trace à moins de 2 km."""
    proches = [i for i, d in enumerate(cumul) if abs(d / 1000 - c["km"]) <= 2]
    if not proches:
        raise ValueError(f"{c['nom']} : km {c['km']} hors de la trace")
    i = max(proches, key=lambda i: points[i][2])
    return col(c["nom"], c.get("alt") or points[i][2], cumul[i] / 1000, points[i])


def apercu_openrunner(lien, nom):
    """Aperçu d'un parcours OpenRunner public, lu comme les parcours du club, avec ses cols."""
    trace = M.lire_openrunner(lien)
    if not trace:
        raise ValueError("lien OpenRunner sans numéro de parcours (attendu : …/route-details/12345678)")
    pv = M.apercu(trace)
    pv.pop("v", None)
    pv["vi"] = M.villages([(la / 1e5, lo / 1e5) for la, lo in M.decoder(pv["ps"], 2)], nom)
    # Position de chaque col sur le tracé complet, d'après sa distance depuis le départ
    points = [(la / 1e5, lo / 1e5) for la, lo in M.decoder(trace["shape"], 2)]
    cumul = cumuler(points)
    echelle = cumul[-1] / trace["len"]
    pv["cols"] = [col(p["name"], p["altitude_in_meter"], p["location_in_meter"] / 1000,
                      point_au_km(points, cumul, p["location_in_meter"] * echelle / 1000))
                  for p in sorted(trace["passes"], key=lambda p: p["location_in_meter"])]
    # Ravitaillements posés par l'auteur : au point le plus proche du tracé (à moins de 500 m)
    pv["ravitos"] = []
    for poi in trace["pois"]:
        if (poi.get("poi_symbol") or {}).get("id") != RAVITAILLEMENT_OPENRUNNER:
            continue
        lieu = (float(poi["latitude"]), float(poi["longitude"]))
        i = min(range(len(points)), key=lambda i: distance(points[i], lieu))
        if distance(points[i], lieu) > 500:
            print(f"Attention : ravitaillement « {poi['title']} » à {distance(points[i], lieu):.0f} m du tracé, ignoré")
            continue
        pv["ravitos"].append(ravito(poi["title"], cumul[i] / echelle / 1000, points[i]))
        # Un col du même nom prend l'orthographe du ravitaillement (« Col de Légrillou » plutôt que « Legrillou »)
        for c in pv["cols"]:
            if M.normaliser(c[0]) == M.normaliser(poi["title"]):
                c[0] = poi["title"]
    pv["ravitos"].sort(key=lambda r: r[1])
    return pv


def nom_fichier(epreuve, parcours):
    """gpx/cyclo-2027-la-lapebie-eth-gran-camin.gpx"""
    mots = M.normaliser(f"{epreuve['date'][:4]} {epreuve['nom']} {parcours['nom']}").split()
    return "gpx/cyclo-" + "-".join("".join(c for c in m if c.isalnum()) for m in mots) + ".gpx"


def main():
    epreuves = json.loads(EPREUVES.read_text(encoding="utf-8"))
    anciennes = json.loads(TRACES.read_text(encoding="utf-8")) if TRACES.exists() else {}
    traces = {}
    M.GPX.mkdir(exist_ok=True)
    for epreuve in epreuves:
        for p in epreuve["parcours"]:
            lien = p.get("gpx") or p.get("openrunner")
            if not lien:
                continue
            fichier = traces[lien]["x"] if lien in traces else nom_fichier(epreuve, p)   # même trace, même fichier
            try:
                if p.get("gpx"):
                    brut = M.telecharger(lien)
                    trace = apercu_gpx(lire_gpx(brut.decode("utf-8", "replace")), p.get("lieux") or p["nom"],
                                       p.get("cols", ()), p.get("ravitos", ()))
                    (M.RACINE / fichier).write_bytes(brut)          # le fichier de l'organisateur, tel quel
                else:
                    trace = apercu_openrunner(lien, p.get("lieux") or p["nom"])
                    titre = f"{epreuve['nom']} {epreuve['date'][:4]} · {p['nom']}"
                    (M.RACINE / fichier).write_text(M.gpx_openrunner(M.lire_openrunner(lien), titre, lien), encoding="utf-8")
                trace["x"] = fichier
            except Exception as err:   # trace indisponible : on garde l'aperçu précédent s'il existe
                print(f"Attention : {epreuve['nom']} · {p['nom']} : {err}")
                if lien in anciennes:
                    traces[lien] = anciennes[lien]
                continue
            traces[lien] = trace
            print(f"{epreuve['nom']} · {p['nom']} : {trace['len'] / 1000:.1f} km, {trace['up']} m D+ calculés "
                  f"(annoncés : {p['km']} km, {p['dp']} m D+), {len(trace['vi'])} villages, cols : "
                  + (", ".join(f"{c[0]} {c[1]} m km {c[2]}" for c in trace["cols"]) or "aucun")
                  + ", ravitaillements : " + (", ".join(f"{r[0]} km {r[1]}" for r in trace["ravitos"]) or "aucun"))
    TRACES.write_text(json.dumps(traces, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    # Traces GPX des parcours qui ne sont plus au programme : retirées
    gardes = {t["x"].split("/")[-1] for t in traces.values() if t.get("x")}
    for vieux in M.GPX.glob("cyclo-*.gpx"):
        if vieux.name not in gardes:
            vieux.unlink()


if __name__ == "__main__":
    main()
