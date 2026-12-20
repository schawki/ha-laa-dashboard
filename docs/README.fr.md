# LAA Dashboard

*Location & Activity Aware Dashboard* pour Home Assistant : un tableau de bord qui s'adapte à la personne qui le regarde. [English](../README.md)

> **Limites.** LAA Dashboard filtre ce que le tableau de bord qu'il construit *affiche*. Ce n'est **pas un contrôle d'accès** : tout utilisateur connecté peut toujours atteindre toutes les entités via l'API ou en tapant l'adresse d'une page. Ne vous y fiez pas pour protéger quelque chose de sensible.

## 0.1 — ce que ça fait

- **Profils** (adulte, enfant, invité…) rattachés aux utilisateurs Home Assistant. Chaque profil limite les pièces, les types d'entités (domaines) et les entités affichées.
- **L'interdiction l'emporte.** Ordre : entité masquée → entité affichée → type masqué → pièces → types. **Les caméras sont masquées par défaut** pour les non-administrateurs ; un profil peut les afficher.
- **Une stratégie de tableau de bord** (`custom:laa-dashboard`) : une vue par étage, une section par pièce, des cartes tuiles natives, d'après vos zones et étages.
- **« Voir comme »** : aperçu dans le panneau des administrateurs.
- **Redirection facultative** des non-administrateurs vers le tableau de bord à l'ouverture de Home Assistant (une fois par session de navigateur).
- Un utilisateur sans profil reçoit le profil par défaut, ou rien. Les administrateurs voient tout.

## 0.2 — où est chacun, et « Maintenant »

- **Localisation de chaque personne**, réglée dans l'onglet **Localisation** du panneau, de deux façons au choix :
  - **d'après ses appareils** (téléphone, montre, bague…) : chaque appareil peut avoir une *source de pièce* (une entité qui donne la pièce, comme le capteur *Zone* de Bermuda), des *suivis de présence* (iCloud3, application compagnon…) et une *entité de charge*. La personne est là où se trouve l'appareil qui a **bougé en dernier** : un téléphone oublié sur un bureau ne bouge pas, la montre qui sort, si. Une nouvelle pièce est acceptée après quelques secondes de stabilité (réglable) ; partir et rentrer comptent tout de suite. Quand les suivis d'un appareil le disent absent, sa pièce est ignorée. En option, un appareil en charge est ignoré.
  - **d'après une entité existante** : un `input_text` ou un capteur qui contient un nom de pièce, une `person` ou un `device_tracker`.
  - Sans réglage, la `person` liée à l'utilisateur donne toujours *à la maison* ou *absent*.
  - **Les activités** (0.2.3) passent avant tout : une entité dont l'état dit que la personne est occupée à un endroit précis (jouer sur la console du salon, par exemple), avec une condition (*est l'une de* / *n'est aucune de*), une pièce (celle de l'entité, ou une pièce choisie) et une entité de confirmation facultative. Pendant l'activité, la personne est dans sa pièce ; quand elle s'arrête, les appareils comptent de nouveau.
- **Indices de pièce** (0.2.4, facultatifs, par personne) : un capteur de présence ou un lecteur d'une pièce dit que quelqu'un y est peut-être, pas qui. Il ne sert que d'indice, quand la pièce est inconnue ou que les appareils n'ont pas bougé depuis un moment (30 minutes par défaut), et c'est indiqué. Il ne l'emporte jamais sur une activité ni sur un appareil qui vient de bouger. Deux façons : d'après Home Structure (le capteur de présence qu'il a retenu et les lecteurs des pièces dont la personne est le seul occupant habituel), ou des entités choisies dans le panneau.
- **Prises et interrupteurs masqués par défaut** (0.2.7) : une prise peut alimenter quelque chose d'important, donc aucune n'apparaît dans le tableau de bord sauf celles listées dans le panneau (une case désactive ce comportement). Les lumières branchées sur une prise restent. Filtre d'affichage seulement, comme le reste.
- **Configuration guidée** : une proposition construite à partir des suivis déjà rattachés à la `person` de l'utilisateur dans Home Assistant, avec la source de pièce et l'entité de charge trouvées sur les mêmes appareils. Les ordinateurs équipés de l'application compagnon sont écartés. Rien n'est deviné à partir des noms, et **rien n'est créé** dans Home Assistant (ni entité, ni assistant).
- **Home Structure est facultatif.** S'il est installé, une personne à la maison dans une pièce inconnue, qui n'a qu'une pièce habituelle, est supposée y être (c'est indiqué ; désactivable par personne).
- **Vue « Maintenant »**, en premier dans le tableau de bord et en direct : où vous êtes ; dans une pièce, ses **commandes essentielles toujours**, allumées ou éteintes, les allumées d'abord (lumières, climatisation, ventilateurs, volets par défaut, réglable dans le panneau, depuis 0.2.8 ; *éteindre les lumières* dès que deux sont allumées), puis les autres appareils en marche (trois éléments ou plus d'un même type regroupés sur une ligne, avec *tout éteindre*) et, replié, le reste de la pièce ; absent, ce qui est encore allumé à la maison, par pièce. Seulement ce que le profil de la personne autorise.
- **Aperçu** du « Maintenant » de chacun, avec une localisation simulée (une pièce, ou absent), dans l'onglet Localisation.


## 0.3 — les pièces autour de vous

- **« Maintenant » autour de la personne**, à la maison : la pièce et **les pièces qui vont avec**, avec toutes leurs commandes essentielles ; puis seulement ce qui est allumé dans les **pièces voisines** (Home Structure), dans **le reste de l'étage** (replié par pièce) et **encore allumé ailleurs**.
- **Pièces qui vont ensemble**, deux façons : choisies dans le panneau (chambre → dressing, salle de bain), ou depuis Home Structure : une pièce sans capteur de présence va avec sa seule voisine qui en a un (un couloir qui mène à plusieurs pièces équipées ne va avec aucune). Dans une pièce rattachée, tout le groupe est affiché.
- **« Encore allumé ailleurs »** est un réglage du profil : *toujours*, *seulement là où personne ne se trouve* (une pièce est occupée quand LAA y place quelqu'un ou que son capteur de présence est actif, la pièce principale comptant pour ses pièces rattachées) ou *jamais*. Administrateurs : toujours. Qui est où n'est jamais envoyé, seulement quelles pièces sont occupées, et seulement pour ce réglage.
- **Les onglets de toute la maison** (un par étage) ne sont plus affichés, sauf si une case du panneau les garde.
- **0.3.1 :** une pièce peut aller avec plusieurs pièces (une salle de bain et un couloir partagés par deux chambres ; dans la pièce partagée elle-même, elle s'affiche seule). Les **voisines** se choisissent par pièce dans le panneau, ou, pour une pièce sans liste, viennent de Home Structure : les passages et, par défaut, les pièces qui partagent un mur.
- **0.3.2 — « Où est chacun »** : un onglet juste après « Maintenant », en direct, avec chaque personne de la maison : la pièce ou la zone, depuis quand et d'après quel appareil (une pièce habituelle ou un indice est marqué comme tel). Un réglage du profil dit ce qu'il montre : *la pièce*, *maison ou absent seulement* ou *masqué* (pas d'onglet, le défaut pour un profil). Les administrateurs voient les pièces. Seul ce que le niveau permet sort de Home Assistant.
- **0.3.3 — onglets ajoutés** : vos propres onglets après « Maintenant » et « Où est chacun » (les horaires de prière, par exemple), réglés dans le panneau : une vue reprise d'un de vos tableaux de bord (Home Assistant envoie ses cartes, elle s'affiche donc même pour quelqu'un qui ne peut pas ouvrir ce tableau de bord, et elle suit ses modifications) ou une liste d'entités. Chaque onglet peut être réservé à certains profils. Les cartes d'une vue reprise s'affichent telles quelles : les filtres du profil ne s'appliquent pas à l'intérieur.
- **0.3.4 — « Sécurité »** : un onglet avec, en haut, un résumé en direct (« tout est fermé », ou ce qui demande l'attention : fuite, fumée, alarme déclenchée ou désarmée, serrure déverrouillée, porte ou fenêtre ouverte), puis les serrures, l'alarme, les portes et fenêtres, les détecteurs et les caméras. Tout est trouvé par type, rien à créer, et limité à ce que le profil peut voir (caméras comprises). Un réglage du profil affiche ou masque l'onglet (affiché par défaut). Depuis 0.3.5, une liste « Jamais dans Sécurité » dans le panneau écarte les doublons ou les appareils encore en test.
- **0.3.6 — mesures de la pièce** : dans « Maintenant », la température, l'humidité et la qualité de l'air (CO₂, PM2.5, PM10, COV, indice de qualité de l'air, ozone, NO₂, CO) de la pièce et des pièces qui vont avec, en pastilles au-dessus de ses commandes ; un appui ouvre le capteur et son historique. Elles suivent la personne d'une pièce à l'autre. Quel capteur, deux façons : celui que retient Home Structure pour chaque type (par défaut, quand il est installé) ou tous les capteurs de la pièce. Les humidificateurs et déshumidificateurs rejoignent les types toujours affichés par défaut.
## Installation

1. HACS → dépôt personnalisé → ce dépôt (catégorie *Intégration*), installer, redémarrer.
2. Paramètres → Appareils et services → ajouter **LAA Dashboard**.
3. Ouvrir **LAA Dashboard** dans le menu latéral (administrateurs) : créer les profils, affecter les utilisateurs, puis **Créer le tableau de bord** (un tableau de bord ordinaire utilisant la stratégie, visible des non-administrateurs) et enregistrer.

Feuille de route : 0.3 situations comme la nuit · 0.4 panneaux permanents et blocs par personne, contenu « absent » choisi selon l'intérêt · 0.5 chacun modifie son propre tableau de bord.
