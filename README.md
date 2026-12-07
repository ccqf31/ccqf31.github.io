# Site du CCQF · Cyclo-Club Quint-Fonsegrives

Site statique publié avec GitHub Pages.

## Contenu du dépôt

- `index.html` : le site (une seule page, sections Le club, Sorties avec la météo, Parcours, Saison, Tour de France, Cyclosportives, Photos, Adhésion, Commande maillot club, Contact, Application mobile, Statistiques d'utilisation).
- `manifest.webmanifest`, `sw.js`, `icons/` : l'application installable sur Android et iPhone.
- `data/sorties.json` : les sorties à venir et les parcours du club, lus par la page à chaque ouverture.
- `gpx/` : les traces GPX proposées au téléchargement (bouton « Télécharger GPX » de chaque aperçu) :
  `gpx/ccqf-…` pour les parcours du club, écrites par `tools/maj_calendrier.py` ; `gpx/cyclo-…` pour les
  cyclosportives, écrites par `tools/cyclosportives.py`.
- `tools/maj_calendrier.py` : met à jour `data/sorties.json` depuis le calendrier Google « FRF Cyclo » et OpenRunner.
- `.github/workflows/maj-calendrier.yml` : lance cette mise à jour toutes les heures et enregistre `data/sorties.json` et `gpx/`.
- `tools/statistiques.py` et `.github/workflows/statistiques.yml` : statistiques de visite (GoatCounter) → `data/stats.json`, chaque matin.
- `tools/cyclosportives.py` : calcule les aperçus des parcours des cyclosportives à partir des traces GPX officielles.
- `source/` : le modèle de la page (`template.html`), les images (`assets/`) et le script qui assemble le site (`build.py`).

## Modifier le site

1. Modifier `source/template.html` (textes, mise en page, styles, comportements).
2. Si besoin, changer la version dans `source/build.py` (`VERSION`, `DATE`) : elle s'affiche dans la section « Application mobile ».
3. Assembler le site, puis enregistrer et pousser les changements :

       python3 source/build.py

`index.html`, `manifest.webmanifest` et `sw.js` sont produits par ce script : ne pas les modifier à la main.

## Calendrier des sorties

Les sorties affichées viennent du calendrier Google « FRF Cyclo » (frfcyclo@gmail.com).

- `tools/maj_calendrier.py` lit le calendrier, repère les 4 prochaines sorties du dimanche et leur lien Garmin,
  retrouve la trace OpenRunner de chaque parcours (distance, dénivelé, profil, tracé) et écrit `data/sorties.json`.
- La section « Les parcours du club » liste les parcours au programme des douze prochains mois.
  Les aperçus déjà calculés sont réutilisés : OpenRunner n'est interrogé que pour les nouveaux parcours.
- La page lit `data/sorties.json` à chaque ouverture. Si le fichier manque, elle affiche le dernier état connu.
- `.github/workflows/maj-calendrier.yml` lance la mise à jour toutes les heures et enregistre le fichier s'il a changé.

Lancer une mise à jour à la main :

    pip install -r tools/requirements.txt
    python3 tools/maj_calendrier.py

Pour qu'une sortie soit bien détaillée, son événement dans le calendrier doit s'appeler « Parcours NNN H » ou « Parcours NNN AH »
(H : sens horaire, AH : sens anti-horaire ; l'ancienne écriture T est aussi comprise) et contenir le lien Garmin.
Le lien OpenRunner peut être dans l'événement ou dans une autre sortie du même parcours. Sinon, la trace est retrouvée
par le lien Garmin : `data/sorties.json` garde, d'une mise à jour à l'autre, la trace OpenRunner connue de chaque
parcours Garmin dans chaque sens (table `traces`). Le script signale une trace OpenRunner dont la version diffère du calendrier.
Un parcours sans trace dans son sens peut être dessiné avec la trace du sens opposé, parcourue à l'envers :
c'est la liste `A_L_ENVERS` de `tools/maj_calendrier.py` (aujourd'hui, le 007 AH à partir du 007 H). Il n'a alors
pas de lien OpenRunner, qui ouvrirait la trace dans le mauvais sens.

Le script vérifie chaque trace : si sa distance s'écarte trop de celle du titre (« 82km »), ou si elle ne passe pas
par la commune que cite le nom du parcours (« Nailloux »), elle vient d'un lien erroné du calendrier et elle est écartée.
Le script essaie alors les liens des sorties passées du même numéro, et garde le premier qui se vérifie.

L'aperçu de chaque tracé nomme ses principaux villages : d'abord les communes citées dans le nom du parcours,
puis les plus peuplées parmi celles dont la mairie est à moins de 600 m du tracé. La liste des communes
(Haute-Garonne et départements voisins, avec la position de leur mairie) est gardée dans `tools/communes.json`,
lue une fois sur geo.api.gouv.fr : supprimer ce fichier pour la relire.

## Traces cherchées sur le compte OpenRunner du club

Quand le calendrier ne donne pas de trace OpenRunner valable pour un parcours (lien absent, ou trace qui ne colle
pas avec la distance ou les communes annoncées), `tools/maj_calendrier.py` cherche parmi les parcours publics du
compte OpenRunner du club (« FRFCYCLO ») ceux du même numéro et du même sens, d'après leur nom (« 005 T C »,
« 005 AH Montbrun-Montesquieu… » : T ou AH pour le sens anti-horaire). Il essaie d'abord le plus récemment modifié
(la dernière version du parcours) et ne garde une trace que si elle se vérifie comme les autres. Cette recherche est
refaite à chaque mise à jour, sans être mémorisée : un parcours créé ou rendu public sur ce compte avec le bon numéro
apparaît sur le site à la mise à jour suivante du robot, sans toucher au calendrier. Un parcours privé n'est pas vu.
Si le calendrier ne donne ni distance ni commune pour un parcours, rien n'est vérifiable : le parcours le plus récent
du compte est retenu, et son nom OpenRunner (« 108 AH v2.0 Giroussens 91km » → « Giroussens ») sert de nom.

## Traces GPX à télécharger

Chaque aperçu de parcours a un bouton « Télécharger GPX ». Le fichier est enregistré sur le site, dans `gpx/` :

- parcours du club : `tools/maj_calendrier.py` écrit une fois pour toutes la trace de chaque parcours de la
  bibliothèque qui a une trace OpenRunner vérifiée (tracé complet, altitude d'après OpenRunner). Le nom du fichier
  contient le numéro de la trace OpenRunner : si le lien change, un nouveau fichier est écrit et l'ancien retiré.
  Un parcours sans trace OpenRunner (lien Garmin seulement) n'a pas de bouton ;
- cyclosportives : `tools/cyclosportives.py` copie le fichier GPX de l'organisateur (La Lapébie) ou écrit la
  trace d'après le parcours OpenRunner (L'Ariégeoise), avec le lien vers l'original.

Le fichier se télécharge sous le nom du parcours (« CCQF - Parcours 124 H - Gratentour.gpx »), sans accents.

## Statistiques de visite (GoatCounter)

Le site compte ses visites avec [GoatCounter](https://www.goatcounter.com), sans cookies ni données personnelles :
pas de bandeau de consentement, une mention en pied de page. Pour l'activer, mettre le code du site GoatCounter
dans `source/build.py` (`GOATCOUNTER = "ccqf31"` pour ccqf31.goatcounter.com), puis assembler le site. Vide, rien
n'est compté ; les copies autonomes (`--apercu`) ne comptent jamais.

Ce qui est compté, dans le tableau de bord GoatCounter :

- les visites, celles de l'application installée à part (chemin `/app/`) ;
- les rubriques vues (`rubrique/sorties`, `rubrique/meteo`, `rubrique/cyclosportive`…), une fois par visite ;
- les gestes (événements) : `apercu/…` et `gpx/…` par parcours, `garmin/…`, `openrunner/…`, `agenda/…`,
  `itineraire`, `inscription/…` et `site/…` des cyclosportives, `accueil/venir-rouler-avec-nous`,
  `tour-de-france/…`, et `lien/…` pour tout lien vers un autre site.

Un bouton se compte en lui donnant un attribut `data-stat="nom/de-l-evenement"`.

La section « Statistiques d'utilisation », en fin de page, montre ces chiffres en graphiques (7, 30 ou 90 jours) :
visites par jour (par semaine sur 90 jours), part de l'application, parcours consultés, traces GPX téléchargées,
rubriques vues, provenance, appareils, clics « S'inscrire ». Elle lit `data/stats.json`, que le robot
`.github/workflows/statistiques.yml` écrit chaque matin avec `tools/statistiques.py`. Il lui faut une clé d'API
GoatCounter (menu du compte → API, droit « Read statistics »), enregistrée comme secret du dépôt sous le nom
`GOATCOUNTER_TOKEN` (Settings → Secrets and variables → Actions). Sans clé ni visite, la section affiche un message
d'attente. Pour essayer la section : `python3 tools/statistiques.py --exemple data/stats.json` écrit des données
inventées, marquées « Données d'exemple » sur la page (ne pas enregistrer ce fichier).

## Météo des sorties de la semaine

La page affiche la météo des sorties du mercredi et du dimanche de la semaine en cours (du lundi au dimanche),
jamais celles de la semaine suivante. Chaque sortie reste affichée jusqu'à son retour, 3 heures après le départ.
Les prévisions viennent d'[Open-Meteo](https://open-meteo.com/) (modèles de Météo-France et autres), demandées par le
navigateur du visiteur à chaque ouverture de la page ; sans réponse, le bloc reste masqué. Pour que la sortie du jour
reste dans la liste, `tools/maj_calendrier.py` garde les sorties parties depuis moins de 4 heures.

## Cyclosportives

La section « Cyclosportives » présente une fiche par épreuve, d'après `source/cyclosportives.json` : nom, date,
lieu, édition, présentation, parcours (nom, km, dénivelé, remarque), site officiel et lien d'inscription.
Pour ajouter une épreuve, ajouter une entrée à ce fichier puis assembler le site (`python3 source/build.py`).
Les fiches sont rangées par date ; une épreuve passée n'est plus affichée à partir du lendemain.

Chaque parcours peut avoir un bouton « Aperçu du parcours » :

- `gpx` : lien de la trace GPX officielle de l'organisateur (La Lapébie), ou `openrunner` : lien d'un parcours
  OpenRunner public, sous la forme `https://www.openrunner.com/route-details/12345678` (L'Ariégeoise).
  L'aperçu s'ouvre dans la même fenêtre que les parcours du club : tracé, kilomètres, villages traversés,
  profil d'altitude, lien vers la trace GPX ou vers OpenRunner. Deux parcours peuvent avoir le même lien
  (La Passéjade et Elles font l'Ariégeoise).
  `arrivee` donne le nom du lieu d'arrivée quand il n'est pas celui du départ (Superbagnères).
  Ces aperçus sont calculés une fois pour toutes, après avoir ajouté ou changé un lien GPX ou OpenRunner :

      python3 tools/cyclosportives.py
      python3 source/build.py

  Le premier script télécharge les traces, écrit `source/cyclosportives-traces.json` et affiche pour chaque parcours
  les kilomètres et le dénivelé calculés à côté des chiffres annoncés, pour vérifier que le lien est le bon.
- `cols` (traces GPX seulement) : les cols annoncés par l'organisateur, par exemple
  `[{"nom": "Col de Menté", "km": 58, "alt": 1349}]`. Chaque col est placé au point le plus haut de la trace
  à moins de 2 km du kilomètre annoncé ; `alt` (altitude officielle) est facultatif. Pour un parcours OpenRunner,
  les cols viennent d'OpenRunner, rien à écrire. Les aperçus les montrent dans la liste « Cols » (un par ligne), par un
  triangle sur la carte et sur le profil, avec leur nom quand il a la place.
- `ravitos` (traces GPX seulement) : les ravitaillements du road book, par exemple
  `[{"nom": "Col de Menté", "km": 58}]` ; un ravitaillement qui porte le nom d'un col est placé à son sommet.
  Pour un parcours OpenRunner, ce sont les points « ravitaillement » posés par l'auteur du parcours.
  Les aperçus les montrent par une banane (liste « Ravitaillements », un par ligne, carte et profil) ; une pinte marque l'arrivée.
- `page` : la page officielle du parcours chez l'organisateur. Elle sert quand le parcours n'a ni trace GPX
  ni lien OpenRunner : le bouton ouvre alors cette page dans un nouvel onglet. Les cartes OpenRunner
  « intégrées » des organisateurs (`embed.html?code=…`) ne s'affichent pas dans une autre page que la leur
  (page blanche) : ne pas les utiliser, demander plutôt le lien `route-details` du parcours.
