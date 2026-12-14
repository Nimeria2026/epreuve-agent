# Point d'entrée des commandes du dépôt POA. Taper « make » pour la liste.

PYTHON ?= python3
UV ?= uv
PNPM ?= pnpm
# Tests Python en parallèle (pytest-xdist) : un processus par cœur logique ; make tests TRAVAILLEURS=1
# pour les lancer un par un (JOURNAL, entrée 258).
TRAVAILLEURS ?= auto
GARDE := 09_outillage/garde/verifier_arborescence.py
# Dans un dossier de campagne, ../<atelier>_campagnes/<nom>/, rien ne se publie, ne s'exporte, ne se
# chiffre ni ne se sauvegarde comme l'atelier (cadrage des interventions, section 5).
EN_CAMPAGNE := $(filter %_campagnes,$(notdir $(patsubst %/,%,$(dir $(CURDIR)))))
HORS_CAMPAGNE = $(if $(EN_CAMPAGNE),@echo "REFUS : make $@ ne se lance pas dans une campagne (cadrage des interventions, section 5)." >&2; exit 7)
CONTRATS := 09_outillage/scripts/generer_contrats.py

.DEFAULT_GOAL := aide
.PHONY: sans-reponse tableau-interne publier sortie preparer-public instantane-tau2 coffre sauvegarder exporter-public strata opencode-cachees campagne cloture gabarit rapport-campagne essai image conteneur aide installer contrats donnees tests temoins mesure mesure-tau2 humain classement journal qwen qualite formater verifier tests-garde installer-hooks verdicts-temoins controle ecrire-fausses fausses-qwen couverture rejouer-gardien rejouer-run complements etat tache pilote strata-inkling-0224 strata-0224 qwen4 strata-qwen4 strata-qwen4-boucle strata-qwen4-0229 strata-qwen4-0229-dflash2

aide: ## Affiche la liste des commandes
	@grep -E '^[a-z0-9-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  make %-18s %s\n", $$1, $$2}'

installer: ## Installe les environnements Python (uv) et TypeScript (pnpm), après un clone ou un changement
	@$(UV) sync --all-packages
	@$(PNPM) install --frozen-lockfile

contrats: ## Régénère le code des contrats depuis les schémas de 01_contrats/
	@$(UV) run --all-packages python $(CONTRATS)

gabarit: ## Régénère la société gabarit depuis 07_societes/gabarit/variables.yaml : état v1, tâches gb01 à gb10, compléments, gravité, classement, gardien (cadrage des interventions, section 11) [VERIFIER=1 : contrôle sans écrire]
	@$(UV) run --all-packages python 09_outillage/scripts/generer_gabarit.py $(if $(VERIFIER),--verifier)

donnees: ## Régénère les états initiaux des sociétés : v1 à v4 de Calorelle, v2 de Domivelle et de Négovelle
	@$(UV) run --all-packages python 09_outillage/scripts/generer_donnees_v1.py
	@$(UV) run --all-packages python 09_outillage/scripts/generer_donnees_v2.py
	@$(UV) run --all-packages python 09_outillage/scripts/generer_donnees_v3.py
	@$(UV) run --all-packages python 09_outillage/scripts/generer_donnees_v4.py
	@$(UV) run --all-packages python 09_outillage/scripts/generer_donnees_domivelle_v2.py
	@$(UV) run --all-packages python 09_outillage/scripts/generer_donnees_negovelle_v2.py

complements: ## Régénère les compléments d'état des tâches de Calorelle : t06 à t45, d01 à d05, la tranche dure
	@$(UV) run --all-packages python 09_outillage/scripts/generer_complements.py

tests: ## Lance tous les tests : EASE, contrats, tâches, garde, PME
	@$(UV) run --all-packages pytest -n $(TRAVAILLEURS)
	@$(PYTHON) -m unittest discover -s 09_outillage/garde/tests
	@$(PNPM) --silent test

temoins: ## Passe les quatre témoins sur le jouet, la PME, ses tâches cachées, le jeu documents, la tranche dure et sa part cachée (TERRAIN=jouet, pme, pme_cachees, documents, dure, dure_v2, dure_cachees, gabarit, v2_calorelle, v2_calorelle_longues, v2_domivelle, v2_domivelle_longues, v2_negovelle ou v2_negovelle_longues pour un seul) ; en parallèle, la moitié des cœurs [PROCESSUS=n]
	@$(if $(PROCESSUS),PROCESSUS=$(PROCESSUS)) $(UV) run --all-packages python -m ease.temoins $(TERRAIN)

qwen: ## Sert Qwen 3.8 27B pour l'agent (port 30100), au premier plan ; refuse si la carte est occupée [102 400 jetons par défaut, celui du Qwen des publications ; CONTEXTE=40960 pour les candidats d'avant]
	@$(if $(CONTEXTE),POA_QWEN_CONTEXTE=$(CONTEXTE)) bash 09_outillage/scripts/servir_qwen.sh --lancer

qwen4: ## Sert Qwen4-35B-A3B (UD-IQ4_XS) par llama.cpp (port 30110, cache q8_0, MTP, contexte de 131 072 jetons), au premier plan ; refuse si la carte ou le port manquent, ou hors de sa fiche ; un run à la fois
	@bash 09_outillage/scripts/servir_qwen4.sh --lancer

strata-qwen4: ## Sert Qwen4-35B-A3B (UD-IQ4_XS) par Strata 0.2.27, préréglage qwen4-iq4xs (port 30004, cache int8, MTP, un créneau), avec son moniteur, dans un terminal à part ; refuse si la carte, la mémoire vive ou le port manquent ; arrêt : strata launch --stop --preset qwen4-iq4xs ; un run à la fois
	@bash 09_outillage/scripts/servir_strata_qwen4.sh --lancer

strata-qwen4-boucle: ## Le même Qwen4-35B-A3B par Strata 0.2.27 avec Loop, préréglage qwen4-iq4xs-boucle (port 30005, deux passes, sans MTP), avec son moniteur, dans un terminal à part ; refuse si la carte, la mémoire vive, le port ou le fichier Loop manquent ; arrêt : strata launch --stop --preset qwen4-iq4xs-boucle ; un run à la fois
	@bash 09_outillage/scripts/servir_strata_qwen4_boucle.sh --lancer

strata-qwen4-0229: ## Sert Qwen4-35B-A3B (UD-IQ4_XS) par Strata 0.2.29, préréglage qwen4-iq4xs-0229 (port 30006, cache int8, MTP à la couche du 2026-12-07, un créneau), avec son moniteur, dans un terminal à part ; refuse si la carte, la mémoire vive ou le port manquent ; arrêt : strata launch --stop --preset qwen4-iq4xs-0229 ; un run à la fois
	@bash 09_outillage/scripts/servir_strata_qwen4_0229.sh --lancer

strata-qwen4-0229-dflash2: ## Le même Qwen4-35B-A3B par Strata 0.2.29 avec le projeteur DFlash2, préréglage qwen4-iq4xs-0229-dflash2 (port 30007, sans couche MTP, sorties différentes du même modèle), avec son moniteur, dans un terminal à part ; refuse si la carte, la mémoire vive, le port ou le pack DFlash2 manquent ; arrêt : strata launch --stop --preset qwen4-iq4xs-0229-dflash2 ; un run à la fois
	@bash 09_outillage/scripts/servir_strata_qwen4_0229_dflash2.sh --lancer

opencode-cachees: ## La séance des tâches cachées sous opencode, sur Flash-Next servi par ce poste (make strata avant, à part ; refuse si un run tourne) ; dans opencode, Tab jusqu'à l'agent cachees
	@bash 09_outillage/scripts/opencode_cachees.sh

strata: ## Sert Qwen 3.8 Flash-Next (IQ3_S) par Strata, préréglage flash-next (port 30001), avec son moniteur, dans un terminal à part ; refuse si la carte, la mémoire vive ou le port manquent ; arrêt : strata launch --stop --preset flash-next ; un run à la fois
	@bash 09_outillage/scripts/servir_strata.sh --lancer

strata-0224: ## Sert Qwen 3.8 Flash-Next (IQ3_S) par Strata 0.2.24, préréglage flash-next-0224 (port 30001, MTP, trois créneaux), avec son moniteur, dans un terminal à part ; refuse si la carte, la mémoire vive ou le port manquent ; arrêt : strata launch --stop --preset flash-next-0224 ; un run à la fois
	@POA_STRATA_PRESET=flash-next-0224 bash 09_outillage/scripts/servir_strata.sh --lancer

strata-inkling-0224: ## Sert Inkling-2-Mini (SQ-20 v2) par Strata 0.2.24, préréglage inkling-0224 (port 30003, cache FP8, DFlash 2, un créneau), avec son moniteur, dans un terminal à part ; refuse si la carte, la mémoire vive ou le port manquent ; arrêt : strata launch --stop --preset inkling-0224 ; un run à la fois
	@bash 09_outillage/scripts/servir_strata_inkling.sh --lancer

mesure: ## Mesure un candidat déclaré sur la PME : CANDIDAT=<identifiant> [TACHES=t01,t03] [REPETITIONS=5] [GARDIEN=1] [CACHEES=1 : publiques et cachées | CACHEES=seules ; avec JEU=dure, domivelle, domivelle_dure, negovelle ou negovelle_dure, la part cachée de ce jeu] [JEU=documents : le jeu de l'étape 6, avec EKE | JEU=dure : la tranche dure | JEU=domivelle, domivelle_dure, negovelle ou negovelle_dure : les autres sociétés | JEU=gabarit : la société gabarit d'une campagne | JEU=v2_calorelle, v2_calorelle_longues, v2_domivelle, v2_domivelle_longues, v2_negovelle ou v2_negovelle_longues : un jeu de la v2 (ADR 0015)]
	@$(UV) run --all-packages python -m ease.mesure $(CANDIDAT) $(if $(TACHES),--taches $(TACHES)) $(if $(REPETITIONS),--repetitions $(REPETITIONS)) $(if $(GARDIEN),--gardien) $(if $(filter seules,$(CACHEES)),--cachees-seules,$(if $(CACHEES),--cachees)) $(if $(JEU),--jeu $(JEU))

essai: ## Un essai de contrôle d'un candidat, depuis un poste : t01, une répétition (sonde, outils, réglages), avant ses lots : CANDIDAT=<identifiant>
	@$(MAKE) --no-print-directory mesure CANDIDAT=$(CANDIDAT) TACHES=t01 REPETITIONS=1

pilote: ## Le pilote de la v2, depuis un poste : les six jeux de la v2, un run à la fois, arrêt au premier jeu en échec : CANDIDAT=<identifiant> [REPETITIONS=1] [DEPUIS=<jeu de la v2> : reprendre à ce jeu] [ADMISES=1 : seulement les tâches admises] [TACHES=ca2999,do2999 : seulement ces codes]
	@$(UV) run --all-packages python -m ease.pilote $(CANDIDAT) $(if $(REPETITIONS),--repetitions $(REPETITIONS)) $(if $(DEPUIS),--depuis $(DEPUIS)) $(if $(filter 1,$(ADMISES)),--admises) $(if $(TACHES),--taches $(TACHES))

humain: ## Poste humain : une personne fait les tâches dans le navigateur, chronométrée, une fois chacune : PERSONNE=p1 TACHES=t19,t04
	@$(if $(PERSONNE),,$(error PERSONNE manque, par exemple PERSONNE=p1))$(if $(TACHES),,$(error TACHES manque, par exemple TACHES=t19,t04))
	@echo "Poste humain : ouvrir http://127.0.0.1:$${POA_POSTE_HUMAIN_PORT:-30200} dans le navigateur, puis « Commencer »."
	@$(UV) run --all-packages python -m ease.mesure humain_$(PERSONNE) --taches $(TACHES) --repetitions 1

classement: ## Classement des tâches publiques : métier, services, contrôle grave, étiquettes, fiche ROME, durées humaines [VERSER=1 : verse les durées du poste humain] [ESTIMER=1 : calcule les durées estimées par la grille] [JEU=dure : la tranche dure | JEU=domivelle ou domivelle_dure : Domivelle | JEU=negovelle ou negovelle_dure : Négovelle | JEU=gabarit : la société gabarit | JEU=v2_calorelle, v2_calorelle_longues, v2_domivelle, v2_domivelle_longues, v2_negovelle ou v2_negovelle_longues : un jeu de la v2] [CACHEES=1 : la part cachée du jeu, pour une séance qui peut la lire]
	@$(UV) run --all-packages python -m ease.classement $(if $(VERSER),--verser) $(if $(ESTIMER),--estimer) $(if $(JEU),--jeu $(JEU)) $(if $(CACHEES),--cachees)

etat: ## Dit, par jeu de la v2 et sans rien calculer, ce qui est périmé : témoins, couverture, durée estimée, motifs (relecture et statut au cahier : « ? » tant qu'ils n'ont pas de registre) [DETAIL=1 : les tâches à reprendre]
	@$(UV) run --all-packages python 09_outillage/scripts/cycle_taches.py etat $(if $(DETAIL),--detail)

tache: ## Passe la chaîne d'une tâche de la v2 et s'arrête au premier écart : contrat, motifs, témoins, couverture, durée ; garde le verdict avec l'empreinte de la tâche : CODE=<code> [MOTIFS=avertir : les signaux des motifs n'arrêtent pas la chaîne, le verdict reste un écart]
	@$(UV) run --all-packages python 09_outillage/scripts/cycle_taches.py tache $(CODE) $(if $(filter avertir,$(MOTIFS)),--motifs-sans-arret)

rapport-campagne: ## Rapport d'une campagne pour l'entreprise, en Markdown à compléter (cadrage des interventions, annexe C) : CANDIDATS=campagne_<nom>[,<référence>] [REPETITIONS=5] [GARDIEN=1] ; dans 99_local/rapports/, jamais par-dessus un rapport existant
	@$(UV) run --all-packages python -m ease.rapport_campagne --candidats $(CANDIDATS) $(if $(REPETITIONS),--repetitions $(REPETITIONS)) $(if $(GARDIEN),--gardien)

mesure-tau2: ## Mesure un candidat déclaré sur τ²-bench, airline : CANDIDAT=<identifiant> [JEU=verified] [TACHES=0,1,2] [REPETITIONS=5] [SIMULATEUR=gemini_2_5_flash]
	@$(UV) run --all-packages python -m ease.mesure_tau2 $(CANDIDAT) $(if $(JEU),--jeu $(JEU)) $(if $(TACHES),--taches $(TACHES)) $(if $(REPETITIONS),--repetitions $(REPETITIONS)) $(if $(SIMULATEUR),--simulateur $(SIMULATEUR))

poste-mesure: ## Prépare un poste de mesure, copie du dépôt figée sur un commit, seul endroit d'où partent les runs : POSTE=1, 2 ou 3, dans 13_postes/ (ADR 0020) [COMMIT=HEAD]
	@$(PYTHON) 09_outillage/scripts/poste_de_mesure.py --poste $(POSTE) $(if $(COMMIT),--commit $(COMMIT))

image: ## Construit l'image du banc (étape 8) depuis l'archive git d'un commit, poa-banc:<commit> [COMMIT=HEAD]
	@bash 09_outillage/scripts/construire_image.sh $(COMMIT)

conteneur: ## Lance une commande dans le conteneur du banc : RESEAU=aucun|api|machine COMMANDE="make temoins" [COMMIT=HEAD]
	@COMMIT=$(COMMIT) bash 09_outillage/scripts/lancer_conteneur.sh $(RESEAU) $(COMMANDE)

publication: ## Les données, les textes et les images d'une publication, dans 99_local/publication/<date>_<sujet>/ (de quoi faire npm run paquet) : SUJET=premier_post [SANS_PNG=1 : pages HTML seules] [CANDIDATS=a,b : ces seuls candidats, pour voir les données avant que tous soient mesurés] [INSTANTANE=AAAA-MM-JJ : l'instantané de τ²-bench de ce jour, le plus récent gardé sinon]
	@d=99_local/publication/$$(date +%Y-%m-%d)_$(SUJET) && $(UV) run --all-packages python -m ease.donnees_publication $(SUJET) --sortie $$d/donnees.json --video $$d/donnees_video.json --textes $$d/textes.json $(if $(INSTANTANE),--instantane $(INSTANTANE)) $(if $(CANDIDATS),--candidats $(CANDIDATS)) && $(UV) run --all-packages python -m ease.publication $(SUJET) --donnees $$d/donnees.json --sortie $$d $(if $(SANS_PNG),--sans-png)

campagne: ## Ouvre une campagne pour une entreprise : un clone privé de l'atelier, hors de lui, sans dépôt distant, dans ../<atelier>_campagnes/NOM/ (cadrage des interventions) : NOM=<nom> [COMMIT=<commit de main>]
	@$(PYTHON) 09_outillage/scripts/campagne.py --nom $(NOM) $(if $(COMMIT),--commit $(COMMIT))

cloture: ## Clôt une campagne, depuis l'atelier : l'attestation de suppression à côté des campagnes, puis le dossier et ses postes supprimés, après le nom retapé (cadrage des interventions, annexe D) : NOM=<nom>
	$(HORS_CAMPAGNE)
	@$(PYTHON) 09_outillage/scripts/cloture.py --nom $(NOM)

publier: ## L'officiel d'une publication, dans 08_publications/<date>_<sujet>/ : SUJET=constat ou premier_post [DATE=AAAA-MM-JJ] [TEMOINS=neufs : repasser les témoins, même si un passage vaut pour ce code] ; témoins des terrains de la publication passés ou repris, manifeste écrit, runs réduits à leurs tâches publiques ; refuse un code non commité, hors de main ou sans étiquette du protocole
	$(HORS_CAMPAGNE)
	@$(UV) run --all-packages python -m ease.publier $(SUJET) $(if $(DATE),--date $(DATE)) $(if $(filter neufs,$(TEMOINS)),--temoins-neufs) $(if $(INSTANTANE),--instantane $(INSTANTANE))

instantane-tau2: ## Garde l'instantané daté du classement d'OpenRouter, d'où viennent les scores publiés de τ²-bench, dans 00_docs/protocole/tau2_openrouter/ (sous CC BY 4.0, sort dans le dépôt public), à commiter : [DATE=AAAA-MM-JJ, aujourd'hui sinon]
	@$(UV) run --all-packages python -m ease.instantane_tau2 $(if $(DATE),--date $(DATE))

sortie: ## Le jour de la sortie en une commande : le constat et le premier post (ou SUJETS=constat), sans commit entre eux, refusés au moindre écart avec les données relues : DATE=AAAA-MM-JJ RELUS=AAAA-MM-JJ ; ne commite, n'exporte ni ne pousse rien
	$(HORS_CAMPAGNE)
	@$(UV) run --all-packages python -m ease.sortie --date $(DATE) --relus $(RELUS) $(if $(SUJETS),--sujets $(SUJETS))

preparer-public: ## Après make sortie et son commit : l'export vérifié dans 99_local/export/epreuve-agent_<DATE>/, devenu le commit qui suit celui du dépôt public, avec ses étiquettes, sans pousser : DATE=AAAA-MM-JJ
	$(HORS_CAMPAGNE)
	@$(PYTHON) 09_outillage/scripts/preparer_public.py --date $(DATE)

coffre: ## Chiffre avec age, dans 12_coffre/, les tâches cachées, les verdicts du juge et les runs publiés entiers qui ont changé ; rien ne s'efface (ADR 0008)
	$(HORS_CAMPAGNE)
	@$(PYTHON) 09_outillage/scripts/coffre.py

sauvegarder: ## Copie 99_local/, 07_societes/prive/ et la clé age dans le dossier chiffré (gocryptfs) de la clé USB, sans rien y effacer : CLE=/media/<utilisateur>/<clé> [INITIALISER=1 : la première fois]
	$(HORS_CAMPAGNE)
	@$(PYTHON) 09_outillage/scripts/sauvegarder.py $(CLE) $(if $(INITIALISER),--initialiser)

exporter-public: ## L'export public d'un commit de l'atelier dans un dossier neuf, vérifié (tâches cachées, clés, interdits, garde), sans rien envoyer : [SORTIE=<dossier>] [COMMIT=HEAD]
	$(HORS_CAMPAGNE)
	@$(PYTHON) 09_outillage/scripts/exporter_public.py $(if $(SORTIE),--sortie $(SORTIE)) $(if $(COMMIT),--commit $(COMMIT))

tableau-interne: ## Le tableau interne de tous les modèles mesurés depuis le début, un candidat par ligne et un tableau par lot, jamais publié : 99_local/rapports/tableau_interne_<date>.md
	@$(UV) run --all-packages python -m ease.tableau_interne

sans-reponse: ## Les tâches à refaire pour un appel au modèle resté sans réponse (protocole, partie 3) : une fois, ses cinq essais dans un run plus récent ; les cachées sans nom, leur liste dans 99_local/sans_reponse/ [CANDIDATS=a,b]
	@$(UV) run --all-packages python -m ease.sans_reponse $(if $(CANDIDATS),--candidats $(CANDIDATS))

rapport: ## Rapport HTML des candidats déclarés, versions courantes des tâches, dans 99_local/rapports/ [REPETITIONS=5] [GARDIEN=1] [CANDIDATS=a,b] [JEU=documents | JEU=dure | JEU=gabarit]
	@$(UV) run --all-packages python -m ease.rapport $(if $(REPETITIONS),--repetitions $(REPETITIONS)) $(if $(GARDIEN),--gardien) $(if $(CANDIDATS),--candidats $(CANDIDATS)) $(if $(JEU),--jeu $(JEU))

etalon: ## Construit le jeu étalon du juge (une seule fois) : 07_societes/commun/etalon/textes.json [AJOUTER=1 : textes des tâches nouvelles] [JEU=dure : étalon et contrôle des consignes de la tranche] [JEU=v2 : refuse, la v2 n'a qu'un contrôle, pas d'étalon] [RUNS=<dossier> : les runs d'un autre dépôt]
	@$(UV) run --all-packages python -m ease.etalon construire $(if $(AJOUTER),--ajouter) $(if $(filter dure,$(JEU)),--dure) $(if $(filter v2,$(JEU)),--v2) $(if $(RUNS),--runs $(RUNS))

etiqueter: ## Étiquette le jeu étalon à l'aveugle, texte par texte ; q pour s'arrêter, on reprend où on en était [QUI=alexandre] [MOITIE=1] [CONTROLE=1] [JEU=dure | JEU=v2] [NEUVES=1 : les seules consignes que le contrôle n'a pas étiquetées] [TACHES=t48 : ces seules tâches]
	@$(UV) run --all-packages python -m ease.etalon etiqueter $(if $(QUI),--qui $(QUI)) $(if $(MOITIE),--moitie) $(if $(CONTROLE),--controle) $(if $(filter dure,$(JEU)),--dure) $(if $(filter v2,$(JEU)),--v2) $(if $(NEUVES),--neuves) $(if $(TACHES),--taches $(TACHES))

etalonner: ## Le juge face au jeu étalon étiqueté, en heures creuses de DeepSeek sauf HEURES_PLEINES=1 [QUI=alexandre] [AVEC=<prénom>] [MOITIE=1] [CONTROLE=1] [JEU=dure | JEU=v2] [NEUVES=1] [TACHES=t48] [CACHE=<fichier> : verdicts à part, pour un juge neuf] [HEURES_PLEINES=1 : au tarif plein, le double]
	@$(UV) run --all-packages python -m ease.juge etalonner $(if $(QUI),--qui $(QUI)) $(if $(AVEC),--avec $(AVEC)) $(if $(MOITIE),--moitie) $(if $(CONTROLE),--controle) $(if $(filter dure,$(JEU)),--dure) $(if $(filter v2,$(JEU)),--v2) $(if $(NEUVES),--neuves) $(if $(TACHES),--taches $(TACHES)) $(if $(CACHE),--cache $(CACHE)) $(if $(HEURES_PLEINES),--heures-pleines)

fausses-qwen: ## Qwen écrit 4 réponses fausses par tâche jugée pour le jeu de contrôle (make qwen d'abord) [TACHES=t06,t09] [JEU=dure | JEU=v2 : le contrôle des consignes de la v2]
	@$(UV) run --all-packages python -m ease.fausses_qwen $(if $(TACHES),--taches $(TACHES)) $(if $(filter dure,$(JEU)),--dure) $(if $(filter v2,$(JEU)),--v2)

ecrire-fausses: ## Taper des réponses fausses pour le jeu de contrôle du juge, 4 par tâche jugée, chacune finie par une ligne « . » [QUI=alexandre] [TACHES=t48]
	@$(UV) run --all-packages python -m ease.etalon ecrire $(if $(QUI),--qui $(QUI)) $(if $(TACHES),--taches $(TACHES))

couverture: ## Vérifie que chaque contrôle des tâches est testé sur une réponse juste et une fausse, v1 et jeux de la v2 [JEU=v2_calorelle : ce jeu de la v2 seul, sans les tests d'EASE ; plusieurs séparés par des espaces] [TRAVAILLEURS=1 : pytest dans un seul processus, comme avant ; sinon pytest-xdist, scores fusionnés]
	@TRAVAILLEURS=$(TRAVAILLEURS) $(UV) run --all-packages python 09_outillage/scripts/couverture_controles.py $(JEU)

controle: ## Construit le jeu de contrôle du juge : les textes des runs jugés, neufs pour lui (une seule fois) [AJOUTER=1 : tâches nouvelles] [AJOUTER=1 TACHES=t04 : textes neufs de ces tâches] [JEU=v2 : le contrôle des consignes des jeux de la v2] [RUNS=<dossier> : les runs d'un autre dépôt ; la v2 les lit dans le dépôt principal]
	@$(UV) run --all-packages python -m ease.etalon construire --controle $(if $(AJOUTER),--ajouter) $(if $(filter v2,$(JEU)),--v2) $(if $(TACHES),--taches $(TACHES)) $(if $(RUNS),--runs $(RUNS))

rejouer-gardien: ## Rejoue les appels des runs passés devant les règles du gardien, sans rien exécuter ni payer [TOUS=1] [DETAIL=1] [CORRESPONDANTS=1 : ce que lèveraient les correspondants lus dans les données, D10]
	@node 06_gardien/src/rejouer.ts $(if $(TOUS),--tous) $(if $(DETAIL),--detail) $(if $(CORRESPONDANTS),--correspondants)

rejouer-run: ## Rejoue sans modèle les gestes d'un run devant les tâches d'aujourd'hui : ce qu'une correction change aux verdicts CHEMIN=<run> [TACHES=dvh03,dvh07] [JUGE=1 : juge appelé, clé dans .env]
	@$(UV) run --all-packages python -m ease.rejeu $(CHEMIN) $(if $(TACHES),--taches $(TACHES)) $(if $(JUGE),--juge)

verdicts-temoins: ## Le juge réel tranche une fois les textes des témoins, en heures creuses ; verdicts gardés pour les tests
	@$(UV) run --all-packages python -m ease.verdicts_temoins

relire: ## Relit un à un les désaccords entre le juge et l'étiquetage, après make etalonner [QUI=alexandre] [CONTROLE=1] [JEU=dure | JEU=v2]
	@$(UV) run --all-packages python -m ease.relecture $(if $(QUI),--qui $(QUI)) $(if $(CONTROLE),--controle) $(if $(filter dure,$(JEU)),--dure) $(if $(filter v2,$(JEU)),--v2)

journal: ## Affiche lisiblement un journal d'exécution : CHEMIN=<fichier .jsonl ou dossier de run> [TACHE=t05]
	@$(UV) run --all-packages python -m ease.journal "$(CHEMIN)" $(TACHE)

qualite: ## Contrôle le code : ruff et pyright strict (Python), Biome et tsc strict (TypeScript)
	@$(UV) run --all-packages ruff check
	@$(UV) run --all-packages ruff format --check
	@$(UV) run --all-packages pyright
	@$(PNPM) exec biome check
	@$(PNPM) --silent types

formater: ## Met le code en forme et corrige ce que ruff et Biome savent corriger seuls
	@$(UV) run --all-packages ruff format
	@$(UV) run --all-packages ruff check --fix
	@$(PNPM) exec biome check --write

verifier: ## Compare tout le dépôt au plan arborescence.toml
	@$(PYTHON) $(GARDE)

tests-garde: ## Lance les tests de la garde d'arborescence
	@$(PYTHON) -m unittest discover -s 09_outillage/garde/tests -v

installer-hooks: ## Active les crochets git : la garde avant chaque commit, les tests avant chaque poussée (une fois par clone)
	@chmod +x 09_outillage/hooks/*
	@git config core.hooksPath 09_outillage/hooks
	@echo "Crochets git actifs : 09_outillage/hooks"
