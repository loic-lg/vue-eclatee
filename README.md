# vue-eclatee

Un skill [Claude Code](https://claude.com/claude-code) qui produit une **vue 3D interactive** de
n'importe quel système, assemblée ou éclatée, dans un seul fichier HTML qui s'ouvre d'un
double-clic. Ça marche pour un boîtier électronique, un montage, une architecture logicielle ou un
objet connecté de bout en bout.

Chaque liaison y est tirée d'un point à un autre et des **vérifications automatiques** tournent
à chaque génération. La vue ne fait jamais passer une supposition pour un fait.

![Boîtier électronique en vue éclatée](docs/apercu-boitier.jpg)

![Architecture d'une boutique en ligne, onglet Vérifications](docs/apercu-architecture.jpg)

## Ce que fait la vue

- **Vue assemblée ↔ éclatée** au curseur : les fils suivent les pièces.
- **Liaisons port à port**, avec une couleur par réseau ou par protocole et une légende qui
  sert de filtre.
- **Fiche de chaque pièce** : description, caractéristiques, ports, liens.
- **Statut de chaque valeur** : vérifiée, proposée, hypothèse ou décision à prendre.
- **Vérifications** recalculées à chaque génération :

  | Domaine | Ce qui est vérifié |
  |---|---|
  | Électrique | court-circuit entre alimentations, surtension, masse commune, broches interdites ou oubliées |
  | Mécanique | tout tient dans le boîtier, aucune collision, zones interdites (colonnes de vis…) |
  | Architecture | dépendance remontante, cycles, point de défaillance unique, frontières de confiance franchies sans chiffrement ni authentification, base partagée, pièce orpheline |

## Installer

Dans Claude Code :

```text
/plugin marketplace add loic-lg/vue-eclatee
/plugin install vue-eclatee@vue-eclatee
```

Sans passer par les plugins, on peut aussi copier le dossier `skills/vue-eclatee/` dans
`~/.claude/skills/`, puis relancer Claude Code.

**Prérequis :**
- Python 3.8 ou plus récent, sans aucun paquet à installer ;
- un navigateur ;
- Internet à l'ouverture de la vue, pour charger Three.js.

## Utiliser

Tape `/vue-eclatee`, ou demande simplement :

> Fais-moi une vue éclatée de ma station météo : ESP32, BME280, écran e-paper, batterie 18650,
> boîtier de 120 × 80 × 50 mm. Propose le câblage.

> Montre-moi l'architecture de ce dépôt en 3D, avec les points faibles.

Claude procède dans cet ordre :

1. Il lit tes sources : code, `docker-compose`, manifestes, nomenclature, fiches techniques.
2. Il te demande ce qui manque.
3. Il écrit `vue-3d/<nom>.json`, la source modifiable.
4. Il génère `vue-3d/<nom>.html`.
5. Il te rend les constats, les hypothèses à confirmer et les décisions à prendre, avec sa
   recommandation.

## Comment c'est fait

Le moteur 3D est fourni : Claude n'écrit que des données. Le rendu reste donc stable d'une fois à
l'autre.

| Fichier | Rôle |
|---|---|
| `skills/vue-eclatee/SKILL.md` | la démarche que suit Claude |
| `skills/vue-eclatee/references/format.md` | le format du modèle JSON |
| `skills/vue-eclatee/references/regles.md` | ce que contrôle chaque vérification |
| `skills/vue-eclatee/scripts/assembler.py` | valide le modèle, complète ce qui manque, calcule les vérifications, produit le HTML |
| `skills/vue-eclatee/assets/modele.html` | le moteur 3D (Three.js r128) |
| `skills/vue-eclatee/exemples/` | un boîtier électronique et une architecture complets |

Pour régénérer une vue à la main :

```bash
python3 skills/vue-eclatee/scripts/assembler.py vue-3d/mon-projet.json
```

Pour lancer les tests de l'assembleur :

```bash
cd skills/vue-eclatee/scripts && python3 -m unittest
```

## Limites

- Les collisions comparent des boîtes alignées sur les axes : les fils et les rayons de courbure
  des câbles n'y figurent pas.
- Les formes se limitent aux boîtes et aux cylindres. C'est une vue pour comprendre et vérifier,
  pas un outil de CAO.
- L'interface et les consignes sont en français.

## Licence

[MIT](LICENSE)
