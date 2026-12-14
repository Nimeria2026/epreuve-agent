"""Intègre une tâche vérifiée, de son dossier de brouillon à son jeu de la v2 (ADR 0015, accepté le
2026-11-01, point 9 ; plan d'écriture de la v2, §6.2).

    uv run python 09_outillage/scripts/integrer_tache.py 99_local/brouillons/nd04 \\
        --jeu 07_societes/domivelle/taches_v2/courtes --identifiant dv38_le_nom_parlant

Le brouillon est celui que lit verifier_tache.py : la tâche, `<nom du dossier>.yaml`, son
complément, `complements/<nom>/`, ses témoins, `temoins.yaml`, ses contrôles graves, `graves.yaml`.
Le jeu a la forme que décrit ease.jeux_v2. L'outil fait tout d'abord dans une copie du jeu, dans un
dossier temporaire :

1. le nouveau nom, partout où l'ancien est écrit dans la tâche, et le complément sous ce nom ; une
   ligne d'en-tête dit d'où vient la tâche ; avec --etat, l'état de départ change aussi ;
2. la tâche dans le jeu, son complément dans `complements/`, ses gestes ajoutés à `temoins.yaml`,
   ses contrôles graves à `gravite.yaml` ;
3. les trois témoins joués dans le jeu, par son terrain, comme le banc le fera : les mêmes règles que
   verifier_tache.py (le parfait réussit, le toujours faux et l'inerte échouent, l'inerte tient
   chaque contrôle grave, le toujours faux en fait tomber un).

Sans --ecrire, rien d'autre ne change : l'outil dit ce qu'il ferait et ce qu'il a trouvé. Avec
--ecrire, et seulement s'il n'y a rien à redire, il porte les mêmes fichiers dans le vrai jeu. Il
n'écrase jamais : une tâche, un complément ou des gestes déjà présents sous ce nom l'arrêtent. Le fond
ne change pas : seuls le nom, celui du complément et, avec --etat, l'état de départ. Le classement et
la carte restent à écrire ; il affiche ce qu'il faut y porter. Comme make temoins, à ne pas lancer
pendant qu'un modèle tourne sous Strata ; --sans-temoins n'en joue aucun.

Codes de sortie : 0 intégrée, ou intégrable sans --ecrire ; 1 des écarts, rien d'écrit ; 2 le
brouillon ne se lit pas, ou le nom est déjà pris.
"""

from __future__ import annotations

import argparse
import datetime
import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, cast

import yaml
from ease.cachees import temoins_caches
from ease.chargement import ContratInvalide
from ease.contrats.resultat_execution import ResultatExecution
from ease.contrats.tache import Tache
from ease.fiches import lire_resultat
from ease.gravite import Gravite, lire_gravite
from ease.gravite import ecarts as ecarts_gravite
from ease.jeux_v2 import COMPLEMENTS, FICHIER_GRAVITE, FICHIER_TEMOINS, IDENTIFIANT, taches_du_dossier
from ease.taches import dossier_socle, lire_tache, societe_de
from ease.temoins import TemoinInerte, TemoinParfait, TemoinToujoursFaux, mesurer, terrain_d_un_jeu_v2
from verifier_tache import (
    Brouillon,
    a_couvrir,
    ecarts_des_temoins,
    ecarts_du_dossier,
    lire_brouillon,
    non_juges,
)

ENTETE_TEMOINS = (
    "# Les gestes des témoins de ce jeu de la v2, dans la forme des cachées (ease.jeux_v2,\n"
    "# ease.cachees.temoins_caches) : pour chaque tâche, le parfait (solution) et le toujours faux\n"
    "# (erreur). Écrits par integrer_tache.py, tels que verifier_tache.py les a joués. Tout est fictif.\n\n"
)
ENTETE_GRAVITE = (
    "# Les contrôles graves de ce jeu de la v2 (ease.jeux_v2). Les catégories ne se définissent que\n"
    "# dans 07_taches/public/gravite.yaml ; ce fichier ne porte que les contrôles graves des tâches du\n"
    "# jeu. Écrit par integrer_tache.py. Tout est fictif.\n\n"
)


_PUBLIC = dossier_socle()
"""Où se définissent les catégories des contrôles graves."""


class _SansAncres(yaml.SafeDumper):
    """Écrit chaque geste en clair : une ancre YAML répétée casse la 2e intégration."""

    def ignore_aliases(self, data: Any) -> bool:
        return True


def renommer(texte: str, ancien: str, nouveau: str, complement: str | None, etat: str | None, origine: str) -> str:
    """La tâche sous son nouveau nom : l'ancien remplacé partout où il est écrit en entier, le
    complément sous le nouveau nom, l'état de départ avec etat, et une ligne d'en-tête : origine."""
    texte = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(ancien)}(?![A-Za-z0-9_])", nouveau, texte)
    if complement is not None and complement != ancien:
        texte, nombre = re.subn(rf"(?m)^complement: {re.escape(complement)}[ \t]*$", f"complement: {nouveau}", texte)
        if nombre != 1:
            raise ValueError("la ligne « complement: » de la tâche ne se trouve pas")
    if etat is not None:
        texte, nombre = re.subn(r"(?m)^etat_initial: \S+[ \t]*$", f"etat_initial: {etat}", texte)
        if nombre != 1:
            raise ValueError("la ligne « etat_initial: » de la tâche ne se trouve pas")
    return f"# {origine}\n{texte}"


def ajouter_temoins(chemin: Path, identifiant: str, gestes: dict[str, Any]) -> None:
    """Ajoute les gestes d'une tâche à la fin du temoins.yaml d'un jeu, créé s'il n'existe pas."""
    texte = chemin.read_text(encoding="utf-8") if chemin.is_file() else ENTETE_TEMOINS
    if texte and not texte.endswith("\n"):
        texte += "\n"
    texte = re.sub(r"(?m)^\{\}\n", "", texte)  # un jeu encore vide s'écrit {} : un bloc ne peut pas le suivre
    bloc = yaml.dump({identifiant: gestes}, allow_unicode=True, sort_keys=False, width=100, Dumper=_SansAncres)
    chemin.write_text(texte + bloc, encoding="utf-8")


def ajouter_graves(chemin: Path, identifiant: str, graves: dict[str, str]) -> None:
    """Ajoute les contrôles graves d'une tâche à la fin du gravite.yaml d'un jeu, sous graves:."""
    if not graves:
        return
    if chemin.is_file():
        texte = chemin.read_text(encoding="utf-8")
        donnees: object = yaml.safe_load(texte)
        if not isinstance(donnees, dict) or list(cast(dict[str, Any], donnees)) != ["graves"]:
            raise ValueError(f"{FICHIER_GRAVITE} du jeu : la seule clé graves est attendue")
        if cast(dict[str, Any], donnees)["graves"] in (None, {}):
            texte = re.sub(r"(?m)^graves:.*$", "graves:", texte)
        if not texte.endswith("\n"):
            texte += "\n"
    else:
        texte = ENTETE_GRAVITE + "graves:\n"
    bloc = yaml.dump({identifiant: graves}, allow_unicode=True, sort_keys=False, width=100, Dumper=_SansAncres)
    chemin.write_text(texte + "".join(f"  {ligne}\n" for ligne in bloc.splitlines()), encoding="utf-8")


def nom_pris(jeu: Path, nouveau: str) -> str | None:
    """Pourquoi le nouveau nom ne peut pas entrer dans le jeu, ou None."""
    if not IDENTIFIANT.match(nouveau):
        return f"{nouveau} ne suit pas la règle des noms : un code, puis un nom parlant (dv38_le_nom)"
    if (jeu / f"{nouveau}.yaml").exists():
        return f"{nouveau}.yaml est déjà dans le jeu"
    if (jeu / COMPLEMENTS / nouveau).exists():
        return f"{COMPLEMENTS}/{nouveau} est déjà dans le jeu"
    solutions, _ = temoins_caches(jeu) if jeu.is_dir() else ({}, {})
    if nouveau in solutions:
        return f"{FICHIER_TEMOINS} du jeu a déjà des gestes pour {nouveau}"
    if (jeu / FICHIER_GRAVITE).is_file() and nouveau in lire_gravite(_PUBLIC, jeu).graves:
        return f"{FICHIER_GRAVITE} du jeu a déjà des contrôles graves pour {nouveau}"
    return None


def gestes_bruts(dossier: Path, identifiant: str) -> dict[str, Any]:
    """Les gestes du brouillon tels qu'écrits (solution et erreur), pour les recopier sans les retoucher."""
    donnees = cast(dict[str, Any], yaml.safe_load((dossier / FICHIER_TEMOINS).read_text(encoding="utf-8")))
    return cast(dict[str, Any], donnees[identifiant])


def avec_auteur(texte: str, auteur: dict[str, Any]) -> str:
    """La tâche avec son champ auteur à la fin (ADR 0015, point 6) ; un brouillon qui en a déjà un est
    refusé, pour qu'un auteur ne se remplace jamais sans qu'on le voie."""
    if re.search(r"(?m)^auteur:", texte):
        raise ValueError("le brouillon porte déjà un champ « auteur: »")
    if not texte.endswith("\n"):
        texte += "\n"
    return texte + yaml.dump({"auteur": auteur}, allow_unicode=True, sort_keys=False, width=100, Dumper=_SansAncres)


def porter(
    dossier: Path, brouillon: Brouillon, copie: Path, nouveau: str, etat: str | None, auteur: dict[str, Any]
) -> Tache:
    """Fait l'intégration dans copie, le dossier du jeu ; renvoie la tâche sous son nouveau nom."""
    tache = brouillon.tache
    ancien = tache.identifiant
    jour = datetime.date.today().isoformat()
    origine = (
        f"Intégrée le {jour} par integrer_tache.py (ADR 0015), depuis le brouillon {dossier.name} : "
        f"anciennement {ancien}."
    )
    fichier = dossier / f"{dossier.name}.yaml"
    texte = renommer(fichier.read_text(encoding="utf-8"), ancien, nouveau, tache.complement, etat, origine)
    texte = avec_auteur(texte, auteur)
    copie.mkdir(parents=True, exist_ok=True)
    (copie / f"{nouveau}.yaml").write_text(texte, encoding="utf-8")
    if tache.complement is not None:
        shutil.copytree(dossier / COMPLEMENTS / tache.complement, copie / COMPLEMENTS / nouveau)
    ajouter_temoins(copie / FICHIER_TEMOINS, nouveau, gestes_bruts(dossier, ancien))
    ajouter_graves(copie / FICHIER_GRAVITE, nouveau, brouillon.graves)
    return lire_tache(copie / f"{nouveau}.yaml")


def ecarts_du_jeu(copie: Path, tache: Tache) -> list[str]:
    """Le jeu se relit en entier, la tâche intégrée comprise, et ses contrôles graves collent."""
    try:
        taches = taches_du_dossier(copie)
        solutions, _ = temoins_caches(copie)
        gravite = lire_gravite(_PUBLIC, copie)
    except (ContratInvalide, ValueError, FileNotFoundError) as erreur:
        return [f"le jeu ne se relit pas : {erreur}"]
    ecarts: list[str] = []
    if tache.identifiant not in {t.identifiant for t in taches}:
        ecarts.append(f"{tache.identifiant} n'est pas lue dans le jeu")
    if tache.identifiant not in solutions:
        ecarts.append(f"{FICHIER_TEMOINS} du jeu n'a pas de gestes pour {tache.identifiant}")
    graves = {k: v for k, v in gravite.graves.items() if k == tache.identifiant}
    ecarts += ecarts_gravite(Gravite(gravite.version, gravite.categories, graves), [tache])
    return ecarts


def jouer_dans_le_jeu(copie: Path, tache: Tache, travail: Path) -> dict[str, ResultatExecution]:
    """Le parfait, le toujours faux et l'inerte, une fois chacun, par le terrain du jeu."""
    terrain = terrain_d_un_jeu_v2(
        "integration",
        copie,
        societe_de(tache),
        dossier_etat=travail / "pme",
        version=tache.etat_initial,
        identifiants={tache.identifiant},
    )
    resultats: dict[str, ResultatExecution] = {}
    for temoin in (TemoinParfait(terrain), TemoinToujoursFaux(terrain), TemoinInerte(terrain)):
        run, _ = mesurer(temoin, terrain, travail / "runs", repetitions=1)
        resultats[temoin.identifiant] = lire_resultat(next((run / "resultats").glob("*.json")))
    return resultats


def fichiers_touches(nouveau: str, avec_complement: bool, avec_graves: bool) -> list[str]:
    """Ce que l'intégration écrit dans le jeu, en chemins relatifs à son dossier."""
    touches = [f"{nouveau}.yaml", FICHIER_TEMOINS]
    if avec_complement:
        touches.append(f"{COMPLEMENTS}/{nouveau}/")
    if avec_graves:
        touches.append(FICHIER_GRAVITE)
    return touches


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    analyse.add_argument("dossier", type=Path, help="le dossier du brouillon, qui porte son nom")
    analyse.add_argument("--jeu", type=Path, required=True, help="le dossier du jeu de la v2")
    analyse.add_argument("--identifiant", required=True, help="le nouveau nom de la tâche (ADR 0015, point 2)")
    analyse.add_argument("--etat", help="l'état de départ dans le jeu, s'il change (ADR 0015, point 3)")
    analyse.add_argument("--ecrite-par", required=True, help="qui l'a écrite, version comprise (ADR 0015, point 6)")
    analyse.add_argument("--reprise-par", help="son seul repreneur, celui de la ligne « Reprise par » de l'en-tête")
    analyse.add_argument("--relue-par", action="append", default=[], help="un relecteur, dans l'ordre ; se répète")
    analyse.add_argument("--ecrire", action="store_true", help="écrire dans le vrai jeu, s'il n'y a rien à redire")
    analyse.add_argument("--sans-temoins", action="store_true", help="ne jouer aucun témoin")
    options = analyse.parse_args(arguments)
    dossier: Path = options.dossier.resolve()
    jeu: Path = options.jeu.resolve()
    nouveau: str = options.identifiant
    try:
        brouillon = lire_brouillon(dossier)
    except (ContratInvalide, ValueError, FileNotFoundError) as erreur:
        print(f"Le brouillon ne se lit pas :\n{erreur}", file=sys.stderr)
        return 2
    raison = nom_pris(jeu, nouveau)
    if raison is not None:
        print(f"Le nom est pris : {raison}", file=sys.stderr)
        return 2
    ecarts = ecarts_du_dossier(dossier, brouillon)
    if ecarts:
        for ecart in ecarts:
            print(f"  écart du brouillon : {ecart}")
        print(f"{len(ecarts)} écart(s) : rien n'est écrit.")
        return 1
    tache = brouillon.tache
    touches = fichiers_touches(nouveau, tache.complement is not None, bool(brouillon.graves))
    with tempfile.TemporaryDirectory(prefix="integrer_tache_") as temporaire:
        travail = Path(temporaire)
        copie = travail / "jeu"
        if jeu.is_dir():
            shutil.copytree(jeu, copie)
        avant = {n: (jeu / n).read_bytes() for n in (FICHIER_TEMOINS, FICHIER_GRAVITE) if (jeu / n).is_file()}
        try:
            auteur: dict[str, Any] = {"ecrite_par": options.ecrite_par}
            if options.reprise_par:
                auteur["reprise_par"] = options.reprise_par
            if options.relue_par:
                auteur["relue_par"] = list(options.relue_par)
            integree = porter(dossier, brouillon, copie, nouveau, options.etat, auteur)
        except (ContratInvalide, ValueError) as erreur:
            print(f"  écart : l'intégration ne se fait pas : {erreur}")
            print("1 écart(s) : rien n'est écrit.")
            return 1
        print(
            f"{tache.identifiant} → {integree.identifiant} dans {jeu} : {len(integree.controles)} contrôles, "
            f"{len(brouillon.graves)} grave(s), état {integree.etat_initial}"
        )
        for chemin in touches:
            print(f"  {'écrit' if options.ecrire else 'à écrire'} : {chemin}")
        ecarts = ecarts_du_jeu(copie, integree)
        if not ecarts and not options.sans_temoins:
            resultats = jouer_dans_le_jeu(copie, integree, travail / "temoins")
            for nom, resultat in resultats.items():
                print(
                    f"  {nom} : {'réussi' if resultat.reussie else 'échoué'}, score {resultat.score:.2f}".replace(
                        ".", ","
                    )
                )
            relu = Brouillon(integree, brouillon.solution, brouillon.erreur, brouillon.graves)
            ecarts += ecarts_des_temoins(relu, resultats)
            for etape in a_couvrir(relu, resultats):
                print(f"  à couvrir par un test : « {etape} », que ni le toujours faux ni l'inerte ne font tomber")
            juges = non_juges(resultats[TemoinParfait.identifiant], integree)
            if juges:
                print(f"  non jugé ici, faute de juge : {', '.join(f'« {e} »' for e in juges)}")
        elif options.sans_temoins:
            print("  témoins non joués (--sans-temoins)")
        for ecart in ecarts:
            print(f"  écart : {ecart}")
        if ecarts:
            print(f"{len(ecarts)} écart(s) : rien n'est écrit.")
            return 1
        if options.ecrire:
            changes = [n for n, contenu in avant.items() if (jeu / n).read_bytes() != contenu]
            if changes or nom_pris(jeu, nouveau) is not None:
                print(f"Le jeu a changé pendant l'intégration ({', '.join(changes) or nouveau}) : rien n'est écrit.")
                return 2
            jeu.mkdir(parents=True, exist_ok=True)
            shutil.copy2(copie / f"{nouveau}.yaml", jeu / f"{nouveau}.yaml")
            shutil.copy2(copie / FICHIER_TEMOINS, jeu / FICHIER_TEMOINS)
            if tache.complement is not None:
                shutil.copytree(copie / COMPLEMENTS / nouveau, jeu / COMPLEMENTS / nouveau)
            if brouillon.graves:
                shutil.copy2(copie / FICHIER_GRAVITE, jeu / FICHIER_GRAVITE)
    classement = dossier / "classement.yaml"
    if classement.is_file():
        print(
            f"À porter dans {jeu.name}/classement.yaml, sous {nouveau} : le contenu de {classement.name} du brouillon."
        )
    else:
        print(f"À porter dans {jeu.name}/classement.yaml, sous {nouveau} : ce que dit classement.md du brouillon.")
    print(f"À porter sur la carte des tâches : {tache.identifiant} devient {nouveau}.")
    print("Intégrée." if options.ecrire else "Intégrable : relancer avec --ecrire.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
