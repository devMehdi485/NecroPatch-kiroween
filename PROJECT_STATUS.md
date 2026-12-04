# NecroPatch — état du projet au 4 décembre 2026

Version décrite : branche `main` publiée sur `devMehdi485/NecroPatch-kiroween` (dépôt public, licence MIT), v2 incluse. Échéance communiquée pour Kiroween 2026 : vendredi 4 décembre à 14 h 00 PT / 22 h 00 GMT. Le dépôt ne constitue pas une attestation du règlement du concours.

## 1. Résumé exécutif

**MVP local fonctionnel avec six cibles de migration vérifiées, étendu par six piliers de production (v2).** NecroPatch importe un instantané de sources et l'analyse. Il exécute des scénarios sur l'ancien et le nouvel environnement, conserve les écarts et exporte de quoi les rejouer. Sa preuve porte sur les entrées, sorties et effets observés par le scénario choisi.

La v2 ajoute six briques, détaillées en section 9 et tracées en R12–R17 dans les specs Kiro :
- génération et calibration automatiques des fixtures ;
- migration par vagues topologiques, avec le spécimen multi-fichiers Storefront ;
- réparation par IA multi-fournisseurs (Claude, OpenAI, Gemini, Ollama, OpenAI-compatible), limitée à trois tentatives vérifiées dans Docker ;
- ouverture d'une pull request GitHub avec autopsie ;
- proxy de trafic miroir, avec un seuil de 10 000 requêtes avant bascule ;
- mode public et kit de déploiement.

**Dernière validation : 57 tests réussis, 0 échec.**
- **Suite complète** (`NECROPATCH_LIVE=1`) : 56 réussis et 1 ignoré en 307,51 s. Elle couvre les 26 tests d'origine et les 31 tests v2.
- **Test ignoré, lancé à part avec un vrai modèle** (OpenRouter, `nvidia/nemotron-3-ultra-550b-a55b:free`) : réussi en 104,07 s. La réparation du modèle concorde, y compris sur six montants qu'il n'avait jamais vus.
- **Build de production React** (`npm.cmd run build`) : réussi.

**Limites principales :**
- Claude, OpenAI, Gemini, Ollama et GitHub n'ont été testés que contre des serveurs simulés.
- Aucune instance publique n'est en ligne ; le déploiement fourni tient sur un seul nœud.
- gVisor et Firecracker n'ont pas été exécutés.
- Le verdict de parité ne vaut que pour les cas enregistrés.

Le tableau ci-dessous et les chiffres SQLite qui le suivent restent ceux de l'audit initial du 3 décembre (HEAD `2386cfb`).

| Composant | Constat lors de l'audit du 3 décembre |
|---|---|
| FastAPI | Connexion refusée sur `127.0.0.1:8765/api/providers`. Le serveur local doit être lancé avant la démonstration. |
| Frontend React | `web/dist/index.html` et `web/dist/assets/` présents. En production, FastAPI sert ces fichiers. La page d'accueil sur le port 8765 était inaccessible. |
| Workers | Conteneurs éphémères lancés par comparaison. Les tests attestent leur exécution antérieure. Aucune nouvelle exécution Docker ni vérification de disponibilité des images pendant cet audit. |
| MCP | Serveur stdio lancé par le client Kiro. Découverte et appel de `providers` vérifiés dans l'IDE. Les outils interrogent l'API locale, indisponible lors de cette inspection. |

**SQLite**, lue en mode lecture seule : 9 projets, 5 runs, 0 décision dans la table `reviews`. Parmi les runs, 4 ont le statut `complete` (2 verdicts `matched`, 2 `divergent`) et 1 le statut `inconclusive` (verdict `insufficient evidence`). Les bases temporaires des tests sont distinctes. Ces cinq runs ne constituent donc ni le total des tests ni leur taux de réussite.

## 2. Architecture & structure réelle du dépôt

```text
necropatch/                 Backend et moteur Python
  intake.py, analysis.py    Validation des instantanés, AST, dépendances et OSV
  providers.py, plugins/    Contrats et découverte des adaptateurs de confiance
  service.py, runtime.py    SQLite, orchestration, comparaisons, réparation et Docker
  api.py, __main__.py       API FastAPI, service local et CLI
  mcp.py                   Pont JSON-RPC sur stdio
workers/                   Observateurs Python, PHP, Ruby et navigateur
  browser/                 Construction de l'image Chromium, jQuery et TypeScript
  fastapi/                 Image commune et gabarit de passerelle HTTP
web/                       React, TypeScript, Vite ; sources dans src/
specimens/                 allocation, checkout, invoice, release et rounding
tests/                     workbench, recovery, live, interfaces et model_live
.kiro/                     steering/, specs/necropatch/, settings/ et hooks/
.necropatch/               Base de travail locale workbench.sqlite3
replay.py                  Programme autonome de rejeu du bundle extrait
```

[AnalysisProvider](necropatch/analysis.py) associe un langage, ses extensions et son parseur. L'analyse partage ensuite une traversée d'AST et des heuristiques. [RuntimeProvider](necropatch/providers.py) décrit l'identifiant, les runtimes, les images, l'observateur, le spécimen et les capacités affichées. Ses opérations valident un workflow, produisent un candidat, observent son exécution et peuvent proposer une réparation.

Le registre effectif est le dictionnaire renvoyé par `discover()`. Il charge les modules installés dans `necropatch/plugins/` qui exportent `PROVIDER`, contrôle le type et l'unicité des identifiants et ignore les modules préfixés par un souligné. Une nouvelle langue nécessitant d'autres observations peut aussi nécessiter son image et son harnais.

[Le service](necropatch/service.py) conserve les sources et analyses dans `projects`, les états et tentatives dans `runs`, les décisions humaines dans `reviews` et les interprétations de règles dans `rule_reviews`. SQLite utilise le journal WAL. SHA-256 porte sur du JSON sérialisé de manière déterministe pour l'instantané, le workflow, la référence et les candidats. Les identifiants des images Docker utilisées figurent dans la preuve. Les empreintes permettent un contrôle d'intégrité ; aucune signature d'éditeur n'est établie.

## 3. État des capacités d'analyse statique

| Capacité | Implémentation, preuve et portée |
|---|---|
| Import en lecture seule | Dossier, ZIP ou archive publique GitHub ciblée par SHA de commit complet. Les sources sont copiées sous forme de texte. Limites : 3 000 fichiers, 1 Mio par fichier, 16 Mio au total ; contrôle supplémentaire de 4 000 entrées ZIP. Les tests couvrent notamment traversée de chemins, noms réservés et archives invalides. Les fichiers ignorés dépendent du canal d'import ; l'interface dossier peut écarter un fichier avant l'envoi. |
| Tree-sitter | JavaScript, Java, Python, PHP, Ruby et C# exercés dans le test multilangage. Un arbre contenant des erreurs reçoit le statut `partial parse`. Les fichiers texte sans grammaire restent inventoriés. Les binaires, caches et fichiers d'environnement peuvent être exclus. |
| Dépendances et code mort | Les imports reconnus sont rapprochés des chemins de l'instantané. Une correspondance unique donne une arête `resolved`, une ambiguïté ou un appel inter-fichiers par nom peut donner `possible`, un import sans cible donne `unresolved`. Un symbole défini dont le nom n'a pas d'autre occurrence reconnue est candidat à la revue. Réflexion, callbacks et résolution dynamique limitent la portée de ces conclusions. |
| OSV et CVE | Extraction de versions depuis les formats gérés pour npm, Packagist, PyPI, RubyGems, NuGet et Maven. Recherche OSV par paquet, écosystème et version exacte, puis récupération bornée des alias CVE. Les déclarations non résolues et manifestes malformés alimentent `coverage_gaps`. Une panne réseau peut laisser une recherche incomplète. Le cas jQuery 1.12.4 a renvoyé quatre avis ; Chromium a vérifié leur présence et un lien OSV. |
| Règles métier | Les conditions reconnues sont stockées avec prédicat, fichier, ligne et statut de candidat. Un opérateur peut confirmer ou corriger leur interprétation. La navigation d'un nœud vers la ligne surlignée a été testée. La signification métier reste à valider par une personne connaissant le domaine. |

Les détails de collecte et les cas de régression sont dans [le scanner](necropatch/analysis.py), [l'importateur](necropatch/intake.py) et [les tests du moteur](tests/test_workbench.py).

## 4. Parcours de migration live & preuves comportementales

Avant chaque comparaison, le programme historique s'exécute deux fois depuis un état frais. Une référence stable est figée. Les étapes d'un même cas partagent leur état. Les conteneurs utilisent notamment un réseau désactivé, un utilisateur non privilégié, un système racine en lecture seule, des espaces temporaires et des limites de ressources. Le modèle de réparation s'exécute en dehors des conteneurs applicatifs.

| Parcours | Runtime et observations | Résultats vérifiés | Réparation |
|---|---|---|---|
| PHP 5.6 → 8.4 | CLI Docker 5.6.40 / 8.4.15, scripts JSON ou route HTTP locale, réponses et table SQLite après chaque étape. L'observateur conserve doublons et classes de stockage. | Même reçu, mais deuxième écriture de 1 250 centimes au rejeu d'une facture. Première tentative `divergent`, puis `matched`. Scénario HTTP avec solde initial de 42 également vérifié. | Migration ciblée de `sizeof` et recette de coercition numérique pour une comparaison héritée. Aucun test LLM PHP identifié. |
| Python 2.7 → 3.13 | CPython 2.7.18 / 3.13.9 dans Docker. Entrées/sorties JSON, code de sortie, stderr, HTTP et SQLite selon le workflow. | Allocation entière passée de 6 à 6,5, puis réparée. Tests avec unités entières, négatives et fractionnaires ; scénario HTTP avec base initialisée. Le run LLM `7f8bf1b5452f4ba6a16a1ce2b81ef3cb` passe de `divergent` à `matched`. | Transformations ciblées de `print` et `xrange`, recette de division entière. Pour les crédits, politique décimale spécifiée, proposition produite par Ollama et vérifiée sur six entrées supplémentaires cachées à l'inférence. |
| Legacy JS/jQuery → TypeScript | Worker Playwright 1.58.2, Chromium, jQuery 1.12.4 / 3.7.1. Compilation réelle de TypeScript. Observation du texte sélectionné, du focus, des contrôles et des requêtes. | Checkout `matched`. Un second gestionnaire d'événement a doublé la requête malgré une confirmation visuelle identique ; le contrôle négatif retourne `divergent`. | Conversion ciblée des sources et de liaisons d'événements jQuery. Le parcours navigateur s'arrête après la comparaison du candidat. Les appels de démonstration vers `/api/` reçoivent une réponse synthétique. |

**Preuve insuffisante.** La chaîne enregistrée est `insufficient evidence` avec une espace. Image indisponible, référence instable, erreur d'exécution ou observation indispensable manquante peuvent empêcher un verdict de correspondance. Les tests couvrent notamment le worker indisponible et le registre SQLite manquant dans une observation. Le contrôle est partagé ; aucun décompte de ces cas par langage n'est établi. Côté backend, la limite est d'un candidat initial et de trois réparations. L'activation du modèle est explicite.

**Extension vérifiée en deux étapes.** [Le test inter-interfaces](tests/test_interfaces.py) installe un module supplémentaire de règlement qui réutilise un worker, importe un autre projet depuis la CLI, lance la vérification via MCP et l'interface, puis retrouve une valeur nette de 925. La quatrième famille effectivement livrée est Ruby 2.7.8 → 3.3.8. Elle dispose d'un observateur JSON CLI et d'un cas de manifeste présent/absent avec migration de `File.exists?`. Sa comparaison et son rejeu exporté ont réussi.

**Deux cibles architecturales supplémentaires** exposent un script JSON Python ou PHP migré via `POST /execute` dans FastAPI. Les tests interrogent le document OpenAPI, vérifient les champs de requête/réponse, attendent HTTP 422 en l'absence de payload et rejouent les comportements. Le service PHP a détecté puis réparé le doublon en base. Le code métier continue de s'exécuter dans son interpréteur cible derrière la passerelle. [Tests live et de rejeu](tests/test_live.py) · [Test du modèle](tests/test_model_live.py)

## 5. Interface utilisateur, CLI, export & intégration Kiro

- **Interface React.** Vue d'ensemble, import, spécimens, démo en un clic et historique. La fiche projet propose Analyse, Source, Verification et History. Graphe filtrable, accès à la source, revue des règles, choix de cible, fixtures JSON et remplacement de fichiers candidats sont connectés à l'API. L'écran de comparaison expose les tentatives, patchs, observations, manifeste de preuve, décision humaine et ZIP. La démo groupée lance Invoice, Allocation et Checkout. Les trois liens de résultat ont été vérifiés après rechargement.
- **Cycle de vie.** L'annulation signale l'arrêt au worker. Au démarrage, les comparaisons laissées actives sont classées `interrupted`. Les projets, résultats et avis restent consultables ; une exécution interrompue demande un nouveau lancement. Les tests de récupération utilisent notamment un observateur contrôlé. Une revue conserve le verdict calculé et ajoute un motif.
- **CLI.** `python -m necropatch serve` lance l'application sur le port 8765 par défaut. Les commandes disponibles comprennent `providers`, `projects`, `project`, `specimen`, `import-folder`, `start`, `runs`, `run`, `cancel`, `export` et `mcp`. Le dossier de données peut être choisi avec `NECROPATCH_HOME`.
- **MCP.** Cinq outils stdio : `providers`, `projects`, `analyze`, `verify` et `evidence`. L'essai dans Kiro IDE 1.5.49 a découvert quatre cibles à interface conservée et deux cibles FastAPI. L'essai automatisé du pont a également lancé une vérification et récupéré le rapport.
- **Artefacts Kiro.** `.kiro/steering/architecture.md` documente les décisions. `.kiro/specs/necropatch/` contient `requirements.md`, `design.md`, `tasks.md` et les métadonnées de tâche locales `tasks.meta.json`. `.kiro/settings/mcp.json` déclare le serveur. Les deux hooks livrés utilisent `PostFileSave`. `verify-evidence.json` lance pytest après une édition Python correspondante ; `sync-verification.json` demande la réconciliation du registre après une édition de test ou de spec correspondante. Les deux déclenchements ont été observés dans Kiro, dont une modification effective de `tasks.md`.

**Contenu du ZIP**, selon [Workbench.export](necropatch/service.py) :

| Chemin embarqué | Contenu |
|---|---|
| `legacy/**`, `attempts/<numéro>/**` | Sources historiques et instantané complet de chaque candidat tenté. |
| `workflow.json` | Manifeste exécutable avec cas et étapes de test. |
| `evidence.json`, `source-analysis.json` | Run, phases, empreintes, images, référence, tentatives, différences, observations et décisions disponibles ; analyse et revues de règles. |
| `.kiro/specs/migration-plan/{requirements,design,tasks}.md` | Mini-spec générée pour le rejeu et la revue de ce run. |
| `replay.py`, `requirements.txt`, `README.md` | Pilote de rejeu, dépendances et instructions. |
| `necropatch/{__init__,intake,analysis,providers,runtime,service}.py`, `necropatch/plugins/*.py`, `workers/**` | Code nécessaire à la découverte et à l'observation, harnais et fichiers de construction présents. |

Les tests embarqués sont les fixtures du workflow. La suite pytest du dépôt, les images Docker et la base de travail complète sont extérieures au ZIP. Le pilote recalcule les empreintes, exécute l'historique et le dernier candidat sur les identifiants d'images enregistrés et signale les différences par un code de sortie non nul.

## 6. Ce qui reste non vérifié, limites connues & risques

| Niveau de preuve | Éléments à retenir pour le jury |
|---|---|
| Implémenté et vérifié | Six grammaires, trois parcours initiaux, Ruby CLI, deux passerelles FastAPI, réparation par modèle local sur un cas documenté, rejeu exporté, démo à trois runs, MCP et hooks dans Kiro. |
| Implémenté, validation réelle partielle | Client de complétions configurable avec clé optionnelle ; seule l'inférence locale Ollama est attestée. Import GitHub public par révision implémenté ; aucune validation générale des monorepos, de toutes les variantes de lockfiles ou de dépôts proches des plafonds. Les échecs Docker et réseau sont possibles et figurent dans l'historique. |
| Limité ou absent | Aucun runtime live Java ou C#. Pas de résolution exhaustive des appels dynamiques, de preuve de code mort ni de couverture CVE pour versions inconnues. Les recettes ciblent des constructions précises. La correspondance reste limitée aux scénarios et effets mesurés ; dépendances externes, navigateurs multiples et systèmes distribués demandent d'autres preuves. |
| Exploitation | Application locale mono-utilisateur, un serveur par répertoire de données. L'isolement Docker est implémenté ; aucun audit indépendant de sécurité, essai de charge, déploiement multi-tenant ou objectif de disponibilité mesuré dans les pièces examinées. Les délais à froid dépendent de la machine et des images. |
| Livraison | Mis à jour le 4 décembre 2026 (voir section 8) : dépôt `devMehdi485/NecroPatch-kiroween` public, licence MIT suivie à la racine et reconnue par GitHub, moteur, adaptateurs, spécimens, tests et artefacts `.kiro/` suivis. Le dépôt de la fiche Devpost reste à faire par le titulaire du compte. |

## 7. Checklist finale avant soumission

- [x] **P0 — Figer la version à remettre.** Relire `git status --short`, ajouter les nouveaux modules, workers, spécimens, tests, sources web et artefacts Kiro voulus. Contrôler l'absence de secrets, bases SQLite, sources importées privées, caches et dépendances locales dans les fichiers et l'historique à publier.
- [x] **P0 — Licence et accès public.** Choisir une licence open source avec les ayants droit, ajouter le fichier de licence et vérifier les mentions des composants redistribués. Pousser le commit retenu ; tester l'URL du dépôt et les fichiers `.kiro/` depuis une session anonyme.
- [ ] **P0 — Répéter sur un clone propre** (fait en partie le 4 décembre, voir section 8 ; Kiro et le téléchargement des images non rejoués). Suivre le README, compiler le frontend, préparer les images, lancer FastAPI et vérifier l'accueil et `/api/providers`. Exercer les trois spécimens, un export/rejeu et Kiro. La base et le frontend compilé de ce poste sont locaux ; les liens vers ses runs ne sont pas portables. Archiver le SHA et les résultats de la répétition.
- [ ] **P1 — Vidéo de moins de trois minutes.** Montrer l'import ou l'ouverture d'Invoice, la double écriture malgré un reçu identique, puis la tentative corrigée. Utiliser un run préparé pour inspecter la preuve à l'écran. Montrer brièvement le graphe et l'appel MCP dans Kiro. Chronométrer le montage final et tester le lien sans connexion.
- [ ] **P1 — Fiche Devpost.** Décrire le cas d'usage, préciser les six langages analysés et les quatre familles live, expliquer la portée du verdict. Ajouter dépôt public, licence, vidéo et instructions reproductibles. Vérifier les champs et l'échéance officielle avant validation, puis conserver la confirmation de soumission.

## 8. Vérification de remise — 4 décembre 2026

Mesures prises sur ce poste entre 10 h 40 et 11 h 10 UTC, Docker Engine 29.10.1 (Linux), huit images de travail présentes.

- **Démo groupée.** Le bouton « Run Full Demo (3 Specimens) » a lancé trois runs frais, tous `complete` / `matched` en 183 s : Invoice `0de81a52d1b34ae3b2113ca8caf01f8d`, Allocation `bce4c084b31a4759b7a71e243e729b58`, Checkout `c8a9d650c75e4d2e84d5f6121862917d`.
- **Invoice, cas « Invoice retry », étape 2.** Reçu identique `{"invoice":"N-001","accepted":true}` des deux côtés. Tentative 1 (migration `sizeof` → `count`) : 1 ligne SQLite côté legacy, 2 côté candidat, verdict `divergent`. Tentative 2 (recette `(float)`) : 1 ligne de chaque côté, verdict `matched`. Cause : `0 == "posted"` est vrai en PHP 5 et faux en PHP 8. SHA-256 candidats : `470ff15d…77754e` puis `78462a12…e609784`, identiques dans l'interface et dans `evidence.json`.
- **Export.** ZIP de 36 entrées (35 775 octets). Après extraction, `python replay.py` a rejoué `legacy` et `attempts/2` sans différence (code de sortie 0). Le script nécessite les dépendances de `requirements.txt`.
- **Interface.** Toutes les chaînes visibles du frontend sont en anglais ; le lien d'export affiche « Export replay bundle (.zip) ».
- **Régression.** `NECROPATCH_LIVE=1 python -m pytest -q -s --tb=short tests` : 25 réussis, 1 ignoré (test d'inférence optionnel, `NECROPATCH_MODEL_LIVE` non défini), 298 s. `npm.cmd run build` réussi.
- **Clone propre.** Clone du commit de remise dans un dossier vide, venv neuf, `pip install -r requirements.txt`, `npm ci`, build, serveur sur un port distinct avec `NECROPATCH_HOME` vide : six adaptateurs listés par `/api/providers`, accueil servi, comparaison Invoice reproduite (`divergent` puis `matched`, 2 puis 1 ligne). Les images Docker n'ont pas été retéléchargées et Kiro n'a pas été rouvert sur ce clone.
- **Publication.** L'API GitHub anonyme indique le dépôt `devMehdi485/NecroPatch-kiroween` public, licence MIT. Le SHA publié se lit avec `git ls-remote origin refs/heads/main`.

## 9. Piliers de production v2 — branche locale `v2-pillars` (4 décembre 2026)

Six modules ajoutés, tracés en R12–R17 dans `.kiro/specs/necropatch/` : `fixtures.py` (générateur de fixtures calibré), `topology.py` (vagues topologiques, spécimen Storefront), `repair_agents.py` (Claude via SDK officiel, OpenAI, Gemini, Ollama), `github_pr.py` (PR et autopsie), `shadow.py` (proxy de trafic miroir, seuil de 10 000 requêtes), `public.py` et `deploy/` (mode public, limites, runtime durci).

- **Tests.** `NECROPATCH_LIVE=1 python -m pytest -q -s --tb=short tests` : 56 réussis, 1 ignoré (inférence réelle optionnelle), 307,51 s. Cela couvre les 26 tests existants et les 31 de `tests/test_v2_pillars.py`. `npm.cmd run build` réussi.
- **Modèle réel.** Via OpenRouter (`nvidia/nemotron-3-ultra-550b-a55b:free`, mode OpenAI-compatible), `tests/test_model_live.py` a réussi en 104,07 s. Comparaison `dda53ec9a87e43ddb3e5a4e62e330322` : migration `divergent`, puis réparation du modèle `matched` dès la première proposition (`round` remplacé par `Decimal.quantize(ROUND_HALF_UP)`), et les six montants retenus concordent. Le premier essai avait révélé un défaut de contrat, corrigé depuis : le modèle renvoyait `files` sous forme de dictionnaire.
- **Limites.** Claude, OpenAI, Gemini, Ollama et GitHub n'ont été testés que contre des serveurs locaux simulés ; seul le chemin OpenAI-compatible a été exercé avec un vrai modèle. Aucune instance publique n'existe, ni domaine ni cloud. Le déploiement est mono-nœud, sans haute disponibilité. gVisor et Kata/Firecracker n'ont pas été exécutés sur ce poste. L'autopsie de PR ne contient pas de captures Playwright. Le badge de parité ne vaut que pour les cas enregistrés.