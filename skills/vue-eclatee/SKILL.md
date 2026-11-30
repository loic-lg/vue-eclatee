---
name: vue-eclatee
description: Produit une vue 3D interactive d'un système, assemblée ou éclatée, avec chaque liaison tirée d'un point à un autre et des vérifications automatiques, dans un seul fichier HTML qui s'ouvre d'un double-clic. Marche pour un objet physique (boîtier électronique, montage, câblage broche à broche, pièce à imprimer en 3D) comme pour une architecture informatique (services, bases, files, réseaux, zones de confiance) ou un système mixte (capteurs, passerelle, serveur, cloud). À utiliser dès que l'utilisateur veut voir comment les pièces s'emboîtent, une vue éclatée, une maquette ou une visionneuse 3D, un schéma de câblage, de branchement ou d'architecture, vérifier qu'un montage tient dans un boîtier ou qu'un câblage est cohérent avant de souder ou d'imprimer, ou cartographier les dépendances et les flux d'une application, même s'il ne dit ni « 3D » ni « vue éclatée ».
---

# Vue éclatée

Ce skill produit une vue 3D d'un système : assemblée ou éclatée, chaque liaison tirée de port à
port, et des vérifications recalculées à chaque génération. On y voit comment tout s'emboîte, et
on y repère ce qui cloche avant de souder, d'imprimer ou de déployer.

**Le moteur 3D est fourni ; tu n'écris que des données.** Un fichier `modele.json` décrit les
pièces, leurs ports, les liens et ce qui reste incertain. `scripts/assembler.py` le valide,
complète ce qui manque, calcule les vérifications et produit un fichier HTML autonome. Ne
réécris pas le moteur pour un projet : le rendu resterait instable d'une fois à l'autre, et
c'est tout l'intérêt du skill de l'avoir déjà éprouvé.

## Contenu du skill

| Fichier | Quand le lire |
|---|---|
| `references/format.md` | **toujours**, avant d'écrire le modèle : repère, clés, statuts |
| `references/lire-les-sources.md` | pour extraire le modèle du code, d'un `docker-compose`, d'une nomenclature, de fiches techniques |
| `references/regles.md` | pour comprendre une vérification, la corriger, ou ajouter les constats à déclarer soi-même |
| `exemples/boitier-radio.json` | modèle physique complet (mm, coque, broches, alimentations) |
| `exemples/archi-boutique.json` | modèle logiciel complet (couches, zones de confiance, flux) |
| `scripts/assembler.py` | à exécuter, pas à lire |
| `assets/modele.html` | le moteur ; ne pas le modifier pour un projet |

## Démarche

### 1. Cadrer

Établis en une phrase ce qu'on représente et pourquoi : comprendre un montage, vérifier un
câblage avant de souder, présenter une architecture, chercher les points faibles. Choisis le
`domaine` :

- `physique` : un objet qu'on assemble, en millimètres réels ;
- `logiciel` : une architecture informatique, unité arbitraire, placement automatique ;
- `systeme` : matériel et logiciel vus de haut (capteurs → passerelle → serveur → tableau de
  bord). Le détail d'un boîtier fera l'objet d'une seconde vue `physique`, si on la demande.

### 2. Lire les sources avant de demander

Tout ce qui peut être lu ne doit pas être inventé : code, `docker-compose`, manifestes,
nomenclature, fiches techniques, schémas, modèles 3D, notes de l'utilisateur. Voir
`references/lire-les-sources.md`. Note chaque source lue : elles vont dans `sources`.

Si le projet a déjà une maquette, une visionneuse ou un fichier de CAO, reprends ses cotes et ses
positions, mais dis dans `sources` laquelle des deux fait foi. Ce n'est pas une mesure : ses
valeurs restent `propose`, ou `hypothese` si elle les marque ainsi.

### 3. Faire l'inventaire, puis demander ce qui manque

Dresse la liste des pièces, des ports et des liens. Ce qui manque et qui compte (dimensions
du boîtier, brochage, quel service appelle quel autre), demande-le **en une seule fois**, en
disant pourquoi chaque réponse compte. Si l'utilisateur ne sait pas ou veut avancer, prends une
valeur courante et marque-la `hypothese` avec une `statut_note` qui dit comment la confirmer.
Une vue qui présente une supposition comme un fait est pire que pas de vue du tout.

### 4. Écrire le modèle

Pars de l'exemple le plus proche et adapte-le. Range les fichiers dans le projet de
l'utilisateur, dans un dossier `vue-3d/` (`vue-3d/<nom>.json`), sauf s'il préfère un autre
endroit.

- **Physique** : dimensions réelles en mm, positions explicites (`pos`), éclatement explicite
  (`eclate`) qui sépare les pièces dans un ordre de montage lisible. Décompose chaque pièce en
  quelques boîtes et cylindres : reconnaissable, pas de la CAO. Un élément qui longe deux
  parois fait deux formes, sinon les collisions sont fausses.
  - **Orientation** : décris chaque pièce à plat, comme sur sa fiche technique, puis oriente-la
    avec `rot` (multiples de 90°) : `[180, 0, 0]` pour une carte retournée sous un couvercle,
    `[0, 90, 0]` pour un quart de tour.
  - **Éclatement** : écarte les pièces dans l'ordre inverse du montage. Le couvercle monte le
    plus haut, puis ce qui y est fixé, puis le contenu, du dessus vers le fond. Des décalages de
    l'ordre de la hauteur du boîtier suffisent.
  - **Beaucoup de broches** (barrettes, connecteurs, plus d'une dizaine de ports) : écris un
    petit script qui génère le JSON (une boucle par rangée, au pas de 2,54 mm), garde-le à côté
    du modèle et note-le dans `sources`.
- **Logiciel** : laisse le placement automatique faire ; donne les `couches` et les zones
  (`contenant` de type `zone` avec `confiance`). Vise 8 à 25 pièces. Au-delà, regroupe par
  domaine ou fais plusieurs vues.
- **Partout** : un `statut` honnête sur chaque pièce et chaque lien ; les choix ouverts dans
  `decisions`, avec une recommandation argumentée.

### 5. Assembler

```bash
python3 <dossier-du-skill>/scripts/assembler.py vue-3d/<nom>.json
```

Le script écrit `vue-3d/<nom>.html` et imprime le bilan des vérifications. Une erreur de
données (référence cassée, id dupliqué) arrête tout et dit où elle est : corrige-la et relance.
Ajoute `--json` pour recevoir le bilan complet en JSON, toutes vérifications comprises (y
compris les `ok`), par exemple pour le relire dans un script.

### 6. Lire les vérifications

Un point bloquant a toujours l'une de ces deux causes :

- **le modèle est faux** (position mal recopiée, port oublié) : corrige la donnée ;
- **le système a un vrai problème** (le ruban ne passe pas entre les colonnes de vis, un
  webhook entre sans authentification) : c'est la trouvaille que l'utilisateur est venu
  chercher. Ne maquille jamais le modèle pour la faire disparaître. Montre-la, explique-la,
  propose une ou deux solutions.

Ne modifie jamais une vérification ni le moteur pour faire passer un modèle. Ajoute les
constats que le script ne sait pas calculer dans `verifications_declarees`, avec leur source
(`references/regles.md` liste ceux à examiner par domaine).

### 7. Regarder le résultat

Si tu as un navigateur (navigateur intégré, Claude in Chrome, Playwright), ouvre le HTML. Fais
une capture assemblée, puis une éclatée, et lis la console. Vérifie que :

- rien ne flotte ni ne traverse une paroi sans raison ;
- les fils arrivent sur les bons ports ;
- les étiquettes se lisent ;
- la vue éclatée sépare bien les pièces.

Sans navigateur, dis clairement que le rendu n'a pas été regardé.

### 8. Livrer

Réponds dans cet ordre, sans tableau inutile :

1. le chemin du HTML, et comment l'ouvrir (double-clic ; il faut Internet au premier
   chargement pour Three.js) ;
2. les **constats** : bloquants d'abord, puis points à surveiller, chacun en une phrase avec
   ce qu'il implique ;
3. ce qui est en **hypothèse** et comment le confirmer ;
4. les **décisions** ouvertes, avec ta recommandation. C'est à l'utilisateur de trancher :
   ne les tranche pas dans le modèle ;
5. le chemin du `modele.json`, la source à modifier pour faire évoluer la vue.

## Principes

- **Une seule source de vérité** : le `modele.json`. Si l'utilisateur a aussi un fichier de
  CAO, un schéma ou un dépôt, dis lequel fait foi et garde-les alignés.
- **Le statut fait partie de la donnée.** `verifie` signifie mesuré, testé ou lu dans le code,
  jamais « écrit quelque part ».
- **Les décisions appartiennent à l'utilisateur** (ou à son équipe) : présente les options avec
  une recommandation, ne choisis pas en silence.
- **Limites à dire quand elles comptent** :
  - les collisions comparent des boîtes alignées sur les axes : les fils et les rayons de
    courbure des câbles n'y figurent pas ;
  - les formes se limitent aux boîtes et aux cylindres ;
  - ce n'est pas un outil de CAO.
