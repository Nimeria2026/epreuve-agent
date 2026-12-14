# 02_ease

Le banc de mesure. Langage : Python.

Contient le paquet `ease` : exécuteur des runs, contrôles de l'état final de la PME,
statistiques, fiches de run et génération des rapports, avec ses tests.

N'y met pas le code d'une orchestration, du gardien ou d'EKE. EASE les appelle par MCP ou HTTP,
jamais par import.

Entrées permises : `README.md`, `pyproject.toml`, `src/`, `tests/`.

Contenu actuel :

- `pyproject.toml` : dépendances du paquet, installées par `make installer` ;
- `src/ease/contrats/` : modèles générés depuis `01_contrats/` par `make contrats`, à ne pas
  modifier à la main ;
- `src/ease/chargement.py` : lecture des fichiers JSON ou YAML et contrôle par les schémas ;
- `src/ease/taches.py` : chargement et contrôle des tâches de `07_societes/` ;
- `src/ease/fiches.py` : fiches de run, résultats d'exécution, fiches candidat, sorties de
  candidat, et leurs règles ;
- `src/ease/courriels.py` : lecture d'un courriel de la PME et règles de son contrat ;
- `src/ease/empreintes.py` : empreintes sha256 des données d'un run, pour le rejouer ;
- `src/ease/executeur.py` : lance un candidat sur un jeu de tâches et écrit le run ; le
  candidat reçoit l'énoncé après le préambule de l'environnement, la date et l'heure de la PME
  (`enonce_donne`, JOURNAL, entrée 97) ;
- `src/ease/relais.py` : relais MCP en HTTP sur 127.0.0.1, qui offre les outils de
  l'environnement à un candidat externe ; chaque appel compte une étape, respecte le budget et
  entre au journal ;
- `src/ease/candidat_externe.py` : candidat lancé dans son propre processus (règle 6), avec
  l'adresse du relais, le fichier de l'énoncé et celui de sa sortie ; délai, budget épuisé et
  panne y deviennent un arrêt noté ; avant chaque exécution d'un candidat au tarif des heures
  creuses, le run s'arrête si les heures pleines sont proches ; la carte d'un modèle local est
  relevée pendant l'exécution ;
- `src/ease/creneaux.py` : heures pleines de DeepSeek (1 h à 4 h et 6 h à 10 h UTC, en
  semaine) ; une exécution ne commence pas à moins de 15 minutes d'elles ;
- `src/ease/energie.py` : wattmètre de la carte graphique par nvidia-smi (une mesure toutes les
  500 ms, puissance fois durée) ; un minimum, car la carte seule est vue ; « ? » sans mesure ;
- `src/ease/candidats.py` et `src/ease/candidats/` : les candidats déclarés (fiche,
  configuration, machine, lancement), comme `agent_seul_qwen_local` ;
- `src/ease/mesure.py` : mesure d'un candidat déclaré sur la PME (`make mesure
  CANDIDAT=agent_seul_qwen_local TACHES=t01 REPETITIONS=1`) ; refuse de lancer le run si le
  serveur d'un modèle local ne répond pas à sa sonde, un run DeepSeek en heures pleines, ou un
  second run d'un candidat qui tourne déjà ; avec `GARDIEN=1`, place le gardien entre l'agent et
  la PME et compte ses refus par tâche et par règle, puis vérifie ses traces (`traces.py`) ;
  donne l'énergie de la carte en fin de run ;
- `src/ease/rejeu.py` : rejeu d'un run passé (`make rejouer-run CHEMIN=<run>`) : les appels
  réussis de ses journaux, refaits sans modèle devant les tâches d'aujourd'hui, disent ce qu'une
  correction change aux verdicts ; rien n'est écrit dans `99_local/runs`, aucune tâche cachée
  n'est ouverte, et le juge n'est appelé qu'avec `JUGE=1`. Un run d'épreuves y est renvoyé à
  `src/ease/rejeu_epreuves.py`, qui rejoue chaque épreuve séquence par séquence, arrivées choisies
  sur l'état rejoué, et signale quand une arrivée a changé : les gestes suivants sont alors hors du
  chemin du run ; son branchement à `make rejouer-run` attend l'emplacement des épreuves (ADR) ;
- `src/ease/statistiques.py` : intervalle de Wilson, pass^k, résumé d'un run ;
- `src/ease/etalon.py` : jeu étalon du juge (`make etalon`, `make etiqueter`) : textes écrits
  par les agents aux destinataires jugés, tirés des runs, et réponses fausses écrites exprès ;
  étiquetage à l'aveugle dans le terminal, une question à la fois ;
- `src/ease/juge.py` : le juge, DeepSeek V4.1 Flash, qui dit si une affirmation est vraie pour
  le texte écrit par un agent (`make etalonner`) ; grille fermée, réponse en JSON, texte jugé
  traité comme une donnée ; verdicts gardés par empreinte dans `99_local/juge/` ; étalonnage
  contre les étiquettes, accord par source et réponses fausses acceptées ; refus en heures
  pleines pour l'étalonnage. Entré au banc le 2026-10-06 : `make mesure` le consulte dès
  qu'une tâche porte une vérification `juge_requis`, à toute heure (un appel en heures pleines
  compté au tarif plein), et la fiche de run le note ;
- `src/ease/fausses_qwen.py` : Qwen, servi en local, écrit des réponses fausses pour le jeu de
  contrôle du juge (`make fausses-qwen`), sans voir les critères ;
- `src/ease/verdicts_temoins.py` : le juge réel tranche une fois les textes des témoins
  (`make verdicts-temoins`, en heures creuses) ; verdicts suivis par git, rejoués sans appel
  par les tests et par `make temoins` ;
- `src/ease/rapport.py` : rapport HTML des candidats déclarés (`make rapport`). Pour chaque
  tâche, les exécutions de sa version courante dans le run le plus récent qui les contient toutes, terminé ou interrompu (d'un run
  interrompu, ses tâches complètes seules) ; refus
  d'assembler des runs dont la configuration, les consignes, la machine ou les règles du
  gardien diffèrent ; runs avec gardien tenus à part (`make rapport GARDIEN=1`) ; marges par
  Wilson et par bootstrap à deux niveaux (tâches, puis exécutions), graine fixe ; plancher
  d'inertie ; coût par tâche réussie en dollars, électricité en euros ; un lien vers le récit de
  l'agent pour chaque exécution ;
- `src/ease/journal.py` : lecture d'un journal d'exécution dans un terminal, étape par étape
  (`make journal CHEMIN=<fichier ou dossier de run> TACHE=t05`) ;
- `src/ease/pme.py` : la PME vue par EASE. Remise à zéro de l'état de travail depuis
  `07_societes/calorelle/etats/` dans `99_local/travail/pme/` (dans
  `99_local/travail/pme_<candidat>/` pour `make mesure`, afin que deux candidats tournent en même temps), empreinte de la version, et
  `EnvironnementPME`, qui lance par Node les serveurs MCP de la tâche pour la personne servie et
  leur parle par le client MCP officiel (paquet `mcp`), en stdio ; EKE (`04_eke`), seul service
  en Python, se lance par le Python du dépôt, pour les seules tâches qui le déclarent ; ce que les serveurs écrivent
  sur leur sortie d'erreur va dans `99_local/travail/pme_serveurs.log` (ou
  `99_local/travail/pme_<candidat>_serveurs.log`). Avec un fichier de règles, `EnvironnementPME` ne
  lance que le gardien (`06_gardien`), qui lance les serveurs ; EASE n'en lit que la version et
  l'empreinte des règles, et compte ses refus dans les journaux d'exécution. Une tâche à
  complément d'état (t06 à t13) reçoit en plus `07_societes/calorelle/complements/<nom>/`, posé sur
  l'état de la tâche ; la fiche de run note l'empreinte du complément, et le rapport ne mêle
  jamais deux compléments différents. Un environnement est d'un seul état (v1, v2 ou v3) et refuse
  une tâche partie d'un autre ; `make mesure` refuse des tâches de deux états (`etat_des_taches`).
  Pour les épreuves, `poursuivre` reprend l'état laissé par la séquence précédente sans le remettre
  à zéro, avance l'horloge (`ecrire_horloge`) et pose l'arrivée retenue, puis lance les services ;
- `src/ease/etat_pme.py` : instantané de l'état de la PME, fichiers, courriels, facturation
  (avoirs, et devis à partir de v3) et planning (à partir de v2), lu sur le disque sans passer
  par MCP (règle 3) ;
- `src/ease/verification.py` : vérificateur des contrôles, qui compare l'instantané initial et
  l'instantané final ; `conditions_remplies` y lit, sans juge, les conditions d'arrivée des
  épreuves ;
- `src/ease/epreuves.py` : le moteur des épreuves de synthèse (cadrage du moteur des séquences du
  2026-10-31) : la lecture d'une épreuve et de ses tâches, rangées dans un même dossier, les règles
  du moteur, le choix des arrivées, l'enchaînement des séquences sur un état poursuivi, le bilan sur
  l'épreuve entière et la note en heures ; vérifié sur une épreuve jouet
  (`tests/test_epreuves.py`). `lancer_epreuves` écrit un run d'épreuves : la fiche de run, qui nomme
  les épreuves et les empreintes de leurs arrivées (`jeu_epreuves`), le résultat de chaque séquence
  dans `resultats/`, au contrat des tâches, et celui de chaque épreuve dans `epreuves/`
  (`resultat_epreuve`) ; `lire_resultats_epreuves` les relit et refuse ce qui ne s'accorde pas. Un
  essai en panne se range dans `pannes/` et se reprend du début, deux fois au plus, après quinze
  minutes de pause (`lire_pannes` les relit) ; entre deux séquences, le plafond de coût de l'épreuve
  l'arrête (cadrage du moteur, §9). La
  durée de grille de chaque séquence se calcule dans `classement.py` (`durees_des_sequences`), sur le
  chemin du témoin parfait d'épreuves (`tests/test_run_epreuves.py`) ;
- outils : chaque description garde ce que le service déclare, lecture seule ou non (annotation
  MCP `readOnlyHint`), et le relais la transmet au candidat ; une orchestration s'en sert pour
  savoir quoi faire relire (`03_orchestrations/src/orchestrations/auteur_relecteur.py`). Un
  candidat déclaré avec `acces_lecture: true` reçoit aussi `--mcp-lecture` : un second serveur
  du relais, où ne passent que les outils en lecture seule ; ses appels se comptent hors du
  budget de la tâche (au plus trois par étape du budget), dans
  `journaux/<tâche>_r<k>_lectures.jsonl` (entrée 94), et `make journal` les montre ; chacun de
  ses appels porte la marque `poa/lecture_seule` (`_meta` MCP), pour qu'un service n'en garde
  aucune trace, pas même un courriel marqué lu (entrée 95) ;
- `src/ease/jouet.py` : environnement jouet de l'étape 1, ses deux tâches, leurs solutions et
  leurs erreurs ; il sait aussi poursuivre, et porte l'épreuve jouet (`epreuve_jouet`) : deux jours,
  deux branches d'arrivée, un bilan, pour les tests du moteur et de ses témoins ;
- `src/ease/solutions_calorelle.py` : solutions et erreurs écrites à la main pour les 35 tâches
  publiques, jouées par les témoins à travers les outils MCP de la PME ;
- `src/ease/solutions_documents.py` : celles du jeu « documents » de l'étape 6
  (`07_societes/calorelle/taches_v1/documents/`), dont le témoin parfait lit chaque PDF par EKE ; terrain
  `documents` des témoins (`make temoins TERRAIN=documents`), `make mesure JEU=documents` ;
- `src/ease/cachees.py` : les tâches cachées de `07_societes/prive/`, hors git, leurs compléments
  et leurs témoins ; le module ne connaît que la forme de ces fichiers ;
- `src/ease/temoins.py` : les quatre témoins, sur quatre terrains, le jouet, la PME dans
  l'état v2, où partent les 35 tâches publiques, les tâches cachées et le jeu « documents » (`make temoins`, un peu plus de deux minutes, presque toutes pour la PME ; `make temoins
  TERRAIN=jouet` pour le seul jouet) ; sur la PME, le juge y est rejoué depuis ses verdicts
  gardés ;
- `src/ease/temoins_epreuves.py` : les témoins des épreuves. Chacun joue un parcours écrit d'avance
  dans le `temoins.yaml` de l'épreuve, ses gestes par séquence avec les arrivées attendues et la
  réussite de chaque séquence et du bilan ; le parfait, le toujours faux, l'une fois sur deux (par épreuve),
  l'inerte et les rattrapages, qui prennent une autre branche ; `passer_temoins_epreuves` rend ce qui
  diffère de chaque parcours et les cas d'arrivée qu'aucun ne prend ;
- `src/ease/traces.py` : les traces complètes du gardien (cadrage de la v2, §3.2 et §9.2) : chaque
  geste de l'agent se retrouve dans le journal du gardien, tâche par tâche, ou la tâche est en panne
  pour ce run ; le verdict dans `traces_gardien.json`, que `rapport.executions_completes` lit pour ne
  pas retenir une tâche en panne ; `python -m ease.traces <dossier du run>` pour un run passé
  (`tests/test_traces.py`, de bout en bout par le vrai gardien) ;
- `src/ease/jeux_v2.py` : les jeux de la v2, des tâches publiques dans la forme des parts cachées
  (leurs gestes en YAML, leurs compléments en fichiers), lus par
  `temoins.terrain_d_un_jeu_v2` ; aucun jeu encore déclaré : l'ADR 0015, accepté le
  2026-11-01, les déclare avec les nouveaux états, et l'intégration d'un brouillon par
  `09_outillage/scripts/integrer_tache.py` (`tests/test_integrer_tache.py`) ;
- `src/ease/numeros_agent.py` : les numéros que l'agent crée (un devis, une intervention, un
  courriel envoyé), cherchés là où une épreuve ne doit pas les nommer : ses séquences, son bilan, les
  textes de ses arrivées (`verifier_epreuve.py`, `tests/test_numeros_agent.py`) ;
- `src/ease/rapport_epreuves.py` : les chiffres des épreuves pour le constat (cadrage du moteur,
  §9.3) : les heures faites justes sur les heures des épreuves cachées, avec leur marge, les essais
  réussis, le coût par heure juste, la durée réelle, les fautes graves des séquences, les pannes ; les
  cachées jamais nommées, les exemples publics hors des totaux. Le rapport des tâches ne prend jamais
  un run d'épreuves (`rapport.runs_retenus`) ;
- `src/ease/temoin_externe.py` : le même témoin joué depuis un processus séparé, par le relais :
  il vérifie le chemin des vrais candidats ;
- `src/ease/terrain_tau2.py`, `temoins_tau2.py` et `rejeu_tau2.py` : τ²-bench (airline) en
  terrain d'EASE, servi par `11_bancs_publics` (étape 7) ; ses témoins, et le témoin rejoueur des
  conversations publiées par Sierra ;
- `src/ease/mesure_tau2.py` et `src/ease/candidats_tau2/` : mesure d'un candidat déclaré sur
  τ²-bench (`make mesure-tau2 CANDIDAT=reproduction_tau2_deepseek_flash TACHES=0,1 REPETITIONS=1`),
  face au simulateur d'utilisateur gemini-2.5-flash par OpenRouter, clé `OPENROUTER_API_KEY` dans
  `.env` ; runs dans `99_local/runs_tau2/`, simulateur et son coût dans le champ `banc_public` de
  la fiche ; ces candidats ne sont pas ceux de `make mesure` ;
- `src/ease/gabarit.py` et `src/ease/solutions_gabarit.py` : le monde de la société gabarit des
  campagnes, lu dans `07_societes/gabarit/variables.yaml`, et les gestes de ses témoins, tirés
  de ce monde (`make gabarit`, `make temoins TERRAIN=gabarit`, `make mesure JEU=gabarit`) ;
- `src/ease/rapport_campagne.py` : le rapport d'une campagne pour l'entreprise, en Markdown à
  compléter (`make rapport-campagne`) : les quatre réponses avec leurs marges, chaque échec de
  l'agent avec ses gestes, les limites ; il ne remplace jamais un rapport existant ;
- `tests/` : tests lancés par `make tests`.

## Brancher un agent externe

Pour mesurer l'agent d'une entreprise, dans le dossier de sa campagne (`make campagne` ; cadrage des
interventions, `00_docs/sources/2026-10-26_cadrage_interventions.md`). L'agent tourne sur le poste,
dans son propre processus ; EASE ne l'importe jamais (règle 6). Le chemin est celui de tous les
candidats, et `test_gabarit.py` le vérifie avec le témoin externe (`ease.temoin_externe`), qui
réussit les dix tâches du gabarit par le relais.

1. Ce que l'agent reçoit. EASE lance sa commande, depuis la racine du dépôt, avec trois arguments
   de plus : `--mcp <adresse>`, un serveur MCP en HTTP (transport streamable,
   `http://127.0.0.1:<port>/mcp`) qui présente les outils de la PME pour la personne servie ;
   `--enonce <fichier>`, l'énoncé, après le préambule de l'environnement ; `--sortie <fichier>`,
   où il écrit sa sortie. Chaque appel d'outil compte une étape ; au-delà du budget de la tâche ou
   du délai, EASE l'arrête. Un refus, du service ou du gardien, lui revient comme une erreur
   d'outil.
2. Ce qu'il écrit. Sa sortie suit le contrat `sortie_candidat`
   (`01_contrats/sortie_candidat.schema.json`) : `fin` (`en_cours` pendant l'exécution,
   `termine` quand il rend la main, `erreur` sur une panne de son côté), `detail`,
   `appels_modele`, `consommation` (les jetons par rôle, `"?"` quand il ne les connaît pas) et
   `modeles_renvoyes`. Il la réécrit après chaque appel de modèle : un arrêt garde ce qu'il a
   consommé.
3. Sa déclaration. Un fichier `src/ease/candidats/campagne_<nom>.yaml`, l'identifiant
   `campagne_<nom>` : ce préfixe le tient à part des candidats de l'atelier, et les tests le
   laissent passer. Sur le modèle d'`agent_seul_deepseek_flash.yaml` : la fiche
   (`origine: pret_a_l_emploi`, `division: systeme_complet`, `branchement: mcp`, et
   `conditions_utilisation`, obligatoires pour un produit, avec `publication_permise: "non"` tant
   que l'entreprise n'a rien accepté) ; la configuration, ses modèles et leurs tarifs, ou
   `modeles: []` avec `cout_mesurable: false` quand l'entreprise ne les donne pas ;
   `machine: null` ; le lancement, `module: null`, `commande: [<programme>, <ses arguments>]`,
   lancée depuis la racine du poste (`.venv/bin/python` pour un programme Python du dépôt),
   `arguments: []`, `delai_secondes`, `empreinte_de` (les fichiers de sa configuration dans le
   dépôt de la campagne), `sonde`, `creneau` et `energie` à `null`. Ses clés vont dans le `.env`
   de la campagne, jamais dans la déclaration. La déclaration se commite dans la campagne : un
   poste ne voit que ce qui l'est.
4. Un essai, d'un poste de la campagne (`make poste-mesure POSTE=1`, puis
   `cd 13_postes/1`) : `make mesure CANDIDAT=campagne_<nom> JEU=gabarit TACHES=gb01
   REPETITIONS=1`, et `make journal CHEMIN=<run> TACHE=gb01` pour relire ses appels.
5. La mesure : `make mesure CANDIDAT=campagne_<nom> JEU=gabarit`, avec `GARDIEN=1` pour une
   seconde série derrière le gardien, puis `make rapport JEU=gabarit CANDIDATS=campagne_<nom>`.

Un agent qui ne tourne que dans le nuage de l'entreprise n'atteint pas `127.0.0.1` : il lui faut
un adaptateur sur le poste, qui reçoit les trois arguments et relaie ses appels d'outils au
relais. Sans adaptateur, l'agent n'est pas mesurable par EASE (`branchement: interface` ou
`aucun` dans sa fiche), et le rapport le dit.
