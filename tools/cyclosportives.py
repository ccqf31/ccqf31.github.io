#!/usr/bin/env python3
"""Calcule l'aperçu des parcours des cyclosportives à partir de leurs traces officielles.

Lit source/cyclosportives.json : chaque parcours qui a un lien « gpx » (trace GPX de l'organisateur) ou
« openrunner » (page route-details d'un parcours OpenRunner public) est téléchargé et réduit à un aperçu
(profil d'altitude, tracé simplifié, principaux villages), au même format que les aperçus des parcours
du club. Le résultat est écrit dans source/cyclosportives-traces.json, que source/build.py intègre à la page.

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


def apercu_gpx(points, nom):
    """Aperçu d'une trace : longueur, montée, profil tous les PAS mètres, tracé simplifié, villages."""
    cumul = [0.0]
    for a, b in zip(points, points[1:]):
        cumul.append(cumul[-1] + distance(a, b))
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
    }


def apercu_openrunner(lien, nom):
    """Aperçu d'un parcours OpenRunner public, lu comme les parcours du club."""
    trace = M.lire_openrunner(lien)
    if not trace:
        raise ValueError("lien OpenRunner sans numéro de parcours (attendu : …/route-details/12345678)")
    pv = M.apercu(trace)
    pv.pop("v", None)
    pv["vi"] = M.villages([(la / 1e5, lo / 1e5) for la, lo in M.decoder(pv["ps"], 2)], nom)
    return pv


def main():
    epreuves = json.loads(EPREUVES.read_text(encoding="utf-8"))
    anciennes = json.loads(TRACES.read_text(encoding="utf-8")) if TRACES.exists() else {}
    traces = {}
    for epreuve in epreuves:
        for p in epreuve["parcours"]:
            lien = p.get("gpx") or p.get("openrunner")
            if not lien:
                continue
            try:
                if p.get("gpx"):
                    trace = apercu_gpx(lire_gpx(M.telecharger(lien).decode("utf-8", "replace")), p.get("lieux") or p["nom"])
                else:
                    trace = apercu_openrunner(lien, p.get("lieux") or p["nom"])
            except Exception as err:   # trace indisponible : on garde l'aperçu précédent s'il existe
                print(f"Attention : {epreuve['nom']} · {p['nom']} : {err}")
                if lien in anciennes:
                    traces[lien] = anciennes[lien]
                continue
            traces[lien] = trace
            print(f"{epreuve['nom']} · {p['nom']} : {trace['len'] / 1000:.1f} km, {trace['up']} m D+ calculés "
                  f"(annoncés : {p['km']} km, {p['dp']} m D+), {len(trace['vi'])} villages")
    TRACES.write_text(json.dumps(traces, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
