# 09_outillage

Les outils du dépôt lui-même, pas ceux du projet.

- `garde/` : la garde de l'arborescence (`verifier_arborescence.py`) et ses tests.
- `hooks/` : les crochets git ; `pre-commit` contrôle l'arborescence des fichiers ajoutés, en
  quelques secondes ; `pre-push` lance tous les tests avant chaque poussée et la refuse s'ils
  échouent (ADR 0007).
- `scripts/` : scripts d'entretien du dépôt ; `generer_contrats.py` tire le code des contrats de
  `01_contrats/` (`make contrats`) ; `couverture_controles.py` vérifie que chaque contrôle des
  tâches est testé sur une réponse juste et une fausse (`make couverture`) ;
  `generer_donnees_v1.py` à `generer_donnees_v4.py` écrivent les
  états v1 à v4 de la PME (`make donnees`), et `generer_complements.py` les compléments d'état des tâches de Calorelle, t06 à t45, d01 à
  d05 et la tranche dure (`make complements`) ; `poste_de_mesure.py` prépare les trois postes de mesure, 1, 2 et 3, dans `13_postes/`,
  copies du dépôt figées sur un commit d'où se lancent les runs (`make poste-mesure POSTE=1`) ; `construire_image.sh` construit l'image du
  banc depuis l'archive git d'un commit (`make image`), `lancer_conteneur.sh` y lance une commande
  (`make conteneur`), étape 8 ; `servir_qwen.sh` et `servir_strata.sh` servent les modèles locaux
  (`make qwen`, `make strata`), `servir_qwen4.sh` Qwen4-35B-A3B par llama.cpp (`make qwen4`, vérifié
  par `verifier_qwen4.py`), `servir_strata_qwen4.sh` le même sous Strata 0.2.27 (`make strata-qwen4`) et
  `servir_strata_qwen4_boucle.sh` avec Loop (`make strata-qwen4-boucle`) ;
  `coffre.py` chiffre la copie en ligne de ce qui ne se refait pas
  (`make coffre`, ADR 0008) et `sauvegarder.py` copie l'atelier dans un dossier chiffré par gocryptfs
  sur la clé USB (`make sauvegarder`) ; `verifier_qwen.py` et `verifier_strata.py` comparent un
  moteur local à sa fiche avant `make qwen` et `make strata` ; `exporter_public.py` écrit et
  vérifie l'export public d'un commit (`make exporter-public`, ADR 0010), avec `export/`, le
  `README` public et la liste des textes interdits ; `preparer_cloud.sh` prépare une séance dans le
  cloud ; `taille_banc.py` calcule combien de tâches il faut pour établir un écart entre deux
  candidats ; `analyse_par_tache.py` range chaque tâche d'un constat en saturée, qui départage,
  toute ratée ou instable, d'après les essais que retient le rapport (cadrage de la v2, §4.3) ;
  `generer_donnees_domivelle_v2.py` et `generer_donnees_negovelle_v2.py` écrivent les états v2 de
  Domivelle et de Négovelle, à partir de leur socle (`generer_domivelle_socle.py`,
  `generer_negovelle_socle.py`) ; les `generer_complements_*.py` font de même pour leurs compléments ;
  `generer_gabarit.py`
  écrit la société gabarit des campagnes depuis ses variables (`make gabarit`) ; `campagne.py`
  ouvre une campagne, un clone privé de l'atelier hors de lui, avec sa fiche et sa proposition
  (`make campagne`), et `cloture.py` la clôt : l'attestation de suppression, puis la suppression,
  après le nom retapé (`make cloture`).
  `verifier_epreuve.py` vérifie une épreuve tout juste écrite, dans son dossier de brouillon : le
  contrat, les règles du moteur, les parcours des témoins, les compléments, et aucun numéro créé par
  l'agent nommé dans l'épreuve (`ease.numeros_agent`) ; avec `--temoins`, les cinq témoins joués sur
  la vraie PME avec les compléments du brouillon, sans modèle. `verifier_tache.py` vérifie de même
  une tâche tout juste écrite : son contrat, son complément, ses contrôles graves, puis le parfait,
  le toujours faux et l'inerte joués sur la vraie PME depuis son `temoins.yaml`, la couverture de
  chaque contrôle et ce que le parfait connaît sans l'avoir vu (plan d'écriture de la v2, §8).
  `devoiler_cachees.py` copie les tâches cachées anciennes d'une part en brouillons publics, dans la
  forme que lit `verifier_tache.py`, sans toucher aux originaux (plan d'écriture de la v2, §7).
  `gestes_anciennes_en_yaml.py` porte dans le `temoins.yaml` de chaque jeu de la v2 les gestes des
  anciennes tâches copiées, lus dans le Python de la v1 (`ease.solutions_*`), qui ne change pas ; à
  blanc sans `--ecrire`, et sans rien à porter une fois passé (ADR 0019, commit 2).
  `complements_anciennes_dans_leur_jeu.py` copie dans le `complements/` de son jeu de la v2 le
  complément d'une tâche qui se lirait encore dans `07_societes/<société>/complements/`, sans
  jamais réécrire celui que le jeu porte déjà, et compare son empreinte avant et après ; à blanc
  sans `--ecrire`. Il n'a rien trouvé à copier (ADR 0019, commit 3).
  `renommer_taches_v2.py --societe <société>` renomme les tâches de la v2 d'une société selon le
  registre des codes (`00_docs/protocole/codes_des_taches_v2.csv`) : le fichier, `identifiant`, le
  champ et le dossier du complément, les clés de `temoins.yaml`, `gravite.yaml` et
  `classement.yaml`, et il reporte dans le `gravite.yaml` du jeu les contrôles graves qu'une
  ancienne tâche copiée lisait dans celui de la v1 ; rien de la v1 n'est touché ; à blanc sans
  `--ecrire`. Les verdicts de `make tache` se refont ensuite (ADR 0019, commits 4 à 6).
  `deplacer_jeux_v2.py` déplace les six jeux de la v2 de `07_taches/public/v2/<société>/` vers
  `07_societes/<société>/taches_v2/courtes/` et `longues/`, par `git mv`, sans changer un contenu :
  les verdicts de `make tache` restent à jour ; à blanc sans `--ecrire`, et sans rien à déplacer
  une fois passé (ADR 0019, commit 7).
  `deplacer_jeux_v1.py` déplace de même les jeux de la v1, le gabarit et les fichiers communs de
  `07_taches/public/` vers `07_societes/<société>/taches_v1/`, `reserve_longues/`,
  `07_societes/gabarit/taches/` et `07_societes/commun/`, les sous-dossiers avant leur parent ; à
  blanc sans `--ecrire` (ADR 0019, commit 8).
  `deplacer_etats.py` déplace les états et les compléments des sociétés de `05_pme/societes/<société>/`
  vers `07_societes/<société>/etats/` et `complements/`, avec les variables du gabarit ; les cinq
  README restent jusqu'au commit 11 ; à blanc sans `--ecrire` (ADR 0019, commit 9).
  `ranger_readme_societes.py` range les derniers fichiers suivis des anciens dossiers : les quatre
  README des sociétés dans `07_societes/<société>/`, celui des tâches en `07_societes/README.md`, et
  celui des sociétés ajouté à sa fin ; à blanc sans `--ecrire` (ADR 0019, commit 11).
  `integrer_tache.py` fait passer une tâche vérifiée de son brouillon à son jeu de la v2 (ADR
  0015, `ease.jeux_v2`) : le nouveau nom, la tâche, son complément, ses gestes, ses contrôles
  graves, et son champ `auteur` (`--ecrite-par`, obligatoire, `--reprise-par`, `--relue-par`, ADR
  0015, point 6), d'abord dans une copie du jeu où ses trois témoins sont joués par le terrain du
  jeu ; il n'écrit dans le vrai jeu qu'avec `--ecrire`, s'il n'y a rien à redire, et n'écrase jamais.

Activer les crochets git une fois après chaque clone : `make installer-hooks`.
