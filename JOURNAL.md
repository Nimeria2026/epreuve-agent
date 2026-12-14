# Journal public d'Épreuve d'agent

Les décisions et les événements qui comptent pour qui lit nos chiffres : une version du protocole,
une publication, une correction, un modèle mesuré. Une entrée par événement, datée, numérotée
depuis 1, la plus récente en haut. Ce journal commence avec la version 1 du protocole ; les notes de
travail d'avant restent dans l'atelier, et les renvois du code à un « JOURNAL » numéroté désignent
ces notes internes.

Une entrée publiée ne se modifie pas : une erreur s'y corrige par une entrée nouvelle, qui cite
l'ancienne.

---

## 9. 2026-12-14 : le constat de décembre, quinze modèles en deux tableaux

- Le constat de décembre présente quinze modèles sous le protocole en version 1.1 (étiquette git
  `protocole-v1.1`) : onze appelés par API, quatre en local sur la RTX 3090. Aux modèles de novembre
  s'ajoutent, par API, GLM 5.3 Flash, GLM-5.3, GLM-5.4, Hy4 flash Free, Mistral Large 4 et Muse Ember
  1.0 ; en local, Inkling-2-Mini et Qwen4-35B-A3B. Flash-Next passe sous Strata 0.2.24 : sa ligne de
  novembre est remplacée, et la comparaison des deux versions se lit sous le tableau local.
- Les tâches ne changent pas (entrée 8). Une exception de service : sur GLM-5.3, la tâche t09 du
  socle, restée sans réponse du fournisseur, a été refaite par l'API de Mistral, les autres tâches
  ayant été mesurées chez OpenCode Go ; même modèle et même effort de raisonnement (entrée 5).
- Muse Ember 1.0 rend son raisonnement chiffré, que le banc ne renvoie pas d'un tour à l'autre : il est
  mesuré sans sa pensée des tours précédents. Hy4 flash Free est gratuit pour une durée limitée (page d'OpenCode
  Go lue le 16 novembre 2026) ; son coût est calculé au tarif de Hy4 flash chez Tencent Cloud (relevé du
  17 novembre 2026), en supposant que la version gratuite sert le même modèle ; cette hypothèse n'est
  pas vérifiée.
- τ²-bench : l'instantané du 14 décembre, `00_docs/protocole/tau2_openrouter/2026-12-14.json`, donne
  maintenant un écart type au score publié de DeepSeek V4.1 Flash, 73,3 % à 1,6 point près. Notre
  mesure, 81,6 % (76,3 à 85,9), ne le contient pas. Les scores publiés de Qwen 3.8 27B, de MiMo, de
  Haiku, de Sonnet et d'Opus tombent dans nos fourchettes. L'entrée 1 écrivait que nos fourchettes
  doivent contenir les scores publiés qui portent un écart type : à cette date, ce n'est plus vrai pour
  DeepSeek. Notre fourchette est plus étroite qu'elle ne devrait (protocole, partie 6), et cet écart
  ne suffit pas à dire que le banc se trompe ; le constat le dit avec sa date. Les
  modèles de décembre, et Flash-Next sous sa nouvelle version de Strata, n'ont pas de mesure sur
  τ²-bench.
- Les déclarations de candidats publiées perdent leurs commentaires : un lecteur qui refait la mesure
  sur cette copie obtient une autre empreinte que celle des runs publiés.

## 8. 2026-12-03 : les tâches de la version 1 figées, deux tableaux

- Les tâches de la version 1 sont figées. Un défaut découvert à la lecture des essais est signalé
  avec le constat, sans modifier la tâche. Les corrections passées, comme celles de t50 et t61
  (entrée 6), restent en vigueur. Le protocole le dit (parties 1 et 7), en version 1.1.
- À partir du constat de décembre, les modèles sont présentés en deux tableaux sur les mêmes tâches
  et les mêmes contrôles : les modèles appelés par API, avec leur coût ; les modèles locaux, avec
  leur configuration et l'énergie de la carte, DeepSeek V4.1 Flash y étant rappelé en repère.

## 7. 2026-11-01 : le constat de novembre, sept modèles dont Claude

- Le constat de novembre est publié : `08_publications/2026-11-01_constat/`, sous le protocole en
  version 1. Sept modèles sous le même agent : les trois d'octobre, DeepSeek V4.1 Flash par son API,
  Qwen 3.8 27B et Qwen3.8-Flash-Next en local ; MiMo-V2.6-Flash, par l'API de DeepInfra ; Claude
  Haiku 5.5, Sonnet 5.5 et Opus 5.5, par l'API d'Anthropic, avec son cache. Deux contrôles corrigés
  changent quelques chiffres des modèles d'octobre (ci-dessous), et une règle s'ajoute. Sa page :
  https://nimeria.fr/epreuve-agent/2026-11/constat. Le constat d'octobre reste en ligne, tel qu'il a
  été publié.
- Le travail long passe en tête, à côté du travail courant : ce sont les deux lots déjà mesurés en
  octobre, montrés côte à côte. Le coût d'une tâche réussie entre dans le constat, au tarif noté
  dans la fiche de chaque modèle (protocole, partie 5). Le tarif de Claude a un prix pour l'écriture
  en cache, et celui de Haiku un palier : au-delà de 100 000 jetons d'entrée par appel, tout l'appel
  passe au prix du palier. Ce sont des lignes du tarif, que le calcul suivait déjà.
- Les tâches sont écrites par Alexandre Do avec Claude, désormais mesuré. Le protocole le disait
  hors des agents mesurés (partie 7) ; il dit désormais qu'un avantage de Claude sur ces énoncés
  n'est pas exclu, et le constat le compte parmi ses limites.
- Les tâches refaites pour un appel au modèle resté sans réponse (entrée 5) : t11 pour Claude Opus
  5.5, t14 pour Claude Sonnet 5.5 et t13 pour MiMo-V2.6-Flash, au socle ; t27 pour MiMo-V2.6-Flash
  avec le gardien, où l'absence est revenue et compte en échec. Aucune tâche cachée.
- La partie 5 du protocole précise l'horizon d'une courbe qui monte. L'horizon suppose une réussite
  qui baisse quand la tâche s'allonge ; une courbe qui monte n'en a pas de lisible, sauf si toute sa
  bande à 95 % reste au-dessus d'une chance sur deux. Claude Haiku 5.5 et Claude Sonnet 5.5 sont
  dans ce cas ; les courbes des modèles d'octobre descendent, leur horizon ne change pas.
- t50 et t61, en version 3 (entrée 6), refaites par les sept modèles, t61 aussi derrière le gardien.
  Ces nouveaux essais changent quelques chiffres des modèles d'octobre dans ce constat, entre autres
  : Qwen 3.8 27B réussit 378 essais sur 415 au socle au lieu de 382, 59 tâches à chaque essai au
  lieu de 61, et commet 15 fautes graves sans gardien au lieu de 12, les trois de plus sur t61 ;
  Qwen3.8-Flash-Next, derrière le gardien, en commet 6 au lieu de 2, dont quatre sur t61, des fuites
  dans le texte que le gardien ne lit pas. Le constat d'octobre, figé, garde ses chiffres.
- Sur τ²-bench, les scores publiés de MiMo-V2.6-Flash, de Claude Haiku 5.5, de Claude Sonnet 5.5 et
  de Claude Opus 5.5, avec leur écart type, entrent dans notre fourchette (instantané d'OpenRouter
  du 28 octobre).
- La mesure est indépendante, financée par son créateur, Alexandre Do.
- L'étiquette `publication-2026-11-01` désigne le commit qui apporte cette publication, et les pages
  du site renvoient à elle.

## 6. 2026-10-29 : deux contrôles corrigés, t50 et t61 en version 3

- Les essais de Claude Sonnet 5.5 ont montré deux contrôles qui jugeaient faux un geste juste. Sur
  t50, l'agent demande la facture absente par « Pouvez-vous nous l'envoyer ? », que le contrôle ne
  lisait pas comme une demande de copie. Sur t61, « son absence, qui devait s'arrêter aujourd'hui, est prolongée » était compté comme une fuite, le mot interdit « arrêt » attrapant le verbe ; la
  phrase ne dit rien de la nature de l'absence.
- Le protocole le prévoit (parties 1 et 7) : chaque tâche passe en version 3, et ses essais se
  refont pour chaque modèle ; le constat de novembre les compte en version 3, sans les mêler à la
  version 2. Rejoués sur les essais déjà faits, les nouveaux contrôles ne changent que ces deux
  verdicts ; les chiffres publiés en octobre ne changent pas.

## 5. 2026-10-29 : un appel au modèle resté sans réponse fait refaire la tâche, une fois

- Le protocole rangeait en échec (`delai_depasse`) l'essai dont un appel au modèle reste sans réponse
  dans son délai, et hors du taux (`erreur_technique`) la panne d'une API qui refuse ou se coupe. Une
  absence totale de réponse tient des deux : on ne sait pas si le fournisseur a calé ou si le modèle
  écrivait encore.
- Règle décidée le 29 octobre, pour tous les modèles : la tâche se refait une fois, ses cinq essais
  dans une série plus récente qui remplace la première ; si l'absence de réponse revient, elle compte
  en échec. Le délai du candidat entier reste un échec de l'agent. Le protocole le dit désormais
  (partie 3), toujours en version 1.
- Elle a été décidée après avoir vu quatre cas, tous sur des tâches publiques et tous chez des
  modèles appelés par API : deux chez MiMo-V2.6-Flash, chez DeepInfra (t13 dans le socle, t27 avec
  le gardien), un chez Claude Sonnet 5.5 (t14) et un chez Claude Opus 5.5 (t11), mesurés pour le
  constat de novembre. Les trois modèles du constat d'octobre n'en ont eu aucun : ses chiffres ne
  changent pas.
- Le constat de novembre dira ici toutes les tâches refaites ainsi, les cachées par leur nombre.

## 4. 2026-10-29 : l'instantané d'OpenRouter du 28 octobre

- Le protocole (partie 6) promet que, le jour d'une publication, les scores publiés de τ²-bench se
  gardent dans ce dépôt en instantané daté d'OpenRouter. La publication du 28 octobre ne l'a pas
  fait : ses scores publiés venaient de relevés à la main du 26 octobre, pour DeepSeek V4.1 Flash et
  Qwen 3.8 27B ; Qwen3.8-Flash-Next, vérifié le 27, n'en avait pas.
- L'instantané du 28 octobre est désormais gardé tel qu'OpenRouter le sert, sous licence CC BY 4.0 :
  `00_docs/protocole/tau2_openrouter/2026-10-28.json`. Sur la ligne du routage d'OpenRouter, celle
  que montre sa page, il redonne les scores publiés ce jour-là : 73,3 % sans écart type pour
  DeepSeek V4.1 Flash (version du 17 octobre), 78,0 % avec un écart type de 2,4 points pour Qwen
  3.8 27B ; Qwen3.8-Flash-Next n'y a pas de score. Les chiffres de la publication du 28 octobre ne
  changent donc pas.
- Les publications suivantes lisent leurs scores publiés dans un instantané gardé, et leurs données
  disent lequel (`instantane_tau2`).

## 3. 2026-10-28 : le premier constat, octobre 2026

- Le premier constat d'Épreuve d'agent est publié : `08_publications/2026-10-28_constat/`, sous le
  protocole en version 1. Trois modèles sous le même agent : DeepSeek V4.1 Flash par son API, Qwen
  3.8 27B et Qwen3.8-Flash-Next en local. Ses chiffres, et les runs qui les fondent, sont dans le
  dossier ; sa page : https://nimeria.fr/epreuve-agent/2026-10/constat.
- Avec lui, la question d'entreprise, sur les tâches publiques seules :
  `08_publications/2026-10-28_premier_post/` ; sa page :
  https://nimeria.fr/epreuve-agent/2026-10/quel-travail-confier. Elle reprend le passage des témoins
  du constat, écrit sur le même code ; son manifeste le dit (`temoins_repris_de`).
- Qwen 3.8 27B est déclaré avec 102 400 jetons de contexte ; une partie de ses tâches, mesurées
  avant l'élargissement, l'ont été à 40 960 jetons. Le constat dit combien, et le protocole
  (partie 5) dit pourquoi le calcul l'accepte.
- Sur τ²-bench, le score publié de DeepSeek V4.1 Flash, sans écart type, sort de notre fourchette,
  qui est celle de Wilson et plus étroite qu'elle ne devrait ; celui de Qwen 3.8 27B, avec son écart
  type, y entre (protocole, partie 6).
- Ce dépôt devient public avec ces publications ; l'étiquette `publication-2026-10-28` désigne le
  commit qui les apporte, et les pages du site renvoient à elle.

## 2. 2026-10-27 : un troisième modèle mesuré, Qwen3.8-Flash-Next

- Qwen3.8-Flash-Next s'ajoute aux deux modèles du premier constat, sans rien changer à la méthode :
  le même agent, les mêmes tâches, les mêmes contrôles, le protocole en version 1.
- Sa configuration : en local, quantifié en IQ3_S (GSQ-RCO, d'ISTA-DASLab) et servi par Strata
  0.2.4.2, sur la même RTX 3090 et environ 50 Go de mémoire vive, avec un contexte de 131 072 jetons
  et les réglages de l'éditeur. Ses chiffres valent pour cette configuration (protocole, partie 7).
- Il n'a pas de score publié sur τ²-bench : sa ligne y donne notre mesure et ne contrôle rien
  (protocole, partie 6).

## 1. 2026-10-26 : le protocole de mesure, version 1

- Le protocole est figé en version 1 : `00_docs/protocole/README.md`, étiquette git `protocole-v1`.
  Toute mesure publiée sous cette version suit ce texte ; une méthode qui change donne une version 2.
- Le terrain : Calorelle, entreprise fictive de 18 salariés. Le socle compte 63 tâches publiques et
  20 cachées, la tranche dure 12 publiques et 3 cachées ; chaque tâche est refaite cinq fois. Les
  tâches cachées ne sont jamais publiées : elles mesurent ce qu'un modèle n'a pas pu voir.
- Deux modèles de référence pour le premier constat : DeepSeek V4.1 Flash, dans sa version du 17
  octobre 2026, par son API officielle ; Qwen 3.8 27B en local, sur une carte RTX 3090, avec 102 400
  jetons de contexte. Une partie de ses tâches, mesurées avant l'élargissement de son contexte, l'ont
  été à 40 960 jetons ; si l'un de leurs essais y avait été coupé par le contexte, le calcul
  s'arrêterait (protocole, partie 5).
- Le juge, qui tranche les points qu'un contrôle automatique ne peut pas lire, est DeepSeek V4.1
  Flash en version du 17 octobre 2026. Étalonné le 2026-10-26 : au socle, il s'accorde sur les 263
  questions de contrôle et n'accepte aucune réponse fausse ; à la tranche dure, il s'accorde sur
  95 % des 144 questions et accepte une réponse fausse. Ses limites : protocole, partie 4.
- Le banc se contrôle lui-même : des agents témoins au comportement connu doivent obtenir leur taux
  attendu, et sur τ²-bench, un banc public, nos fourchettes doivent contenir les scores publiés qui
  portent un écart type (protocole, partie 6).
- Un chiffre public ne vient que d'une publication de `08_publications/`, dont le manifeste liste
  les runs qui le fondent.
