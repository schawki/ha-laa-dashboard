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
- **Vue « Maintenant »**, en premier dans le tableau de bord et en direct : où vous êtes ; dans une pièce, ce qui y est allumé (trois éléments ou plus d'un même type regroupés sur une ligne, avec *tout éteindre* pour les lumières, interrupteurs et ventilateurs) et, replié, le reste de la pièce ; absent, ce qui est encore allumé à la maison, par pièce. Seulement ce que le profil de la personne autorise.
- **Aperçu** du « Maintenant » de chacun, avec une localisation simulée (une pièce, ou absent), dans l'onglet Localisation.

## Installation

1. HACS → dépôt personnalisé → ce dépôt (catégorie *Intégration*), installer, redémarrer.
2. Paramètres → Appareils et services → ajouter **LAA Dashboard**.
3. Ouvrir **LAA Dashboard** dans le menu latéral (administrateurs) : créer les profils, affecter les utilisateurs, puis **Créer le tableau de bord** (un tableau de bord ordinaire utilisant la stratégie, visible des non-administrateurs) et enregistrer.

Feuille de route : 0.3 pièces voisines (ce qui peut vous gêner), situations comme la nuit, vues par défaut générées à partir des pièces habituelles et des pièces adjacentes · 0.4 panneaux permanents et blocs par personne, contenu « absent » choisi selon l'intérêt · 0.5 chacun modifie son propre tableau de bord.
