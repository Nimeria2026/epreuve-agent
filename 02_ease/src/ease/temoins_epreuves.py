"""Les témoins des épreuves de synthèse (cadrage du moteur des séquences du 2026-10-31, §5).

Sur une épreuve, un témoin ne joue pas une tâche mais un parcours : les gestes de chaque séquence,
écrits d'avance, avec ce que le moteur doit en dire, l'arrivée posée avant chaque séquence, chaque
séquence réussie ou non, le bilan réussi ou non. Les arrivées étant déterministes, des gestes fixés
font un chemin fixé. Si le moteur dit autre chose, c'est le banc qui se trompe, ou l'épreuve.

Cinq témoins, chacun sur un parcours :

- le parfait : la solution de chaque séquence ; l'épreuve réussie, toutes ses séquences et le bilan ;
- le toujours faux : une faute à chaque séquence ; aucune séquence réussie, ni le bilan ;
- l'une fois sur deux : le parcours parfait à une épreuve sur deux, rien à l'autre : la moitié des
  épreuves réussies, sur un nombre pair d'exécutions ;
- l'inerte : rien à aucune séquence ; l'épreuve en échec ;
- le rattrapage : un chemin qui prend une autre branche des arrivées que le parfait, et rattrape
  plus tard ce qui a manqué ; ce qu'il réussit est écrit dans son parcours.

Ensemble, ils doivent prendre chaque cas d'arrivée de chaque séquence au moins une fois : un cas
qu'aucun ne prend n'est vérifié par personne (couverture des cas).

Les parcours d'une épreuve s'écrivent dans le temoins.yaml de son dossier, à côté de epreuve.yaml :

    parfait:
      sequences:
        - gestes: [[outil, {argument: valeur}], ...]   # la première séquence, sans arrivée
        - arrivee: nom_du_complement                    # l'arrivée attendue avant elle, ou la liste
                                                        # des arrivées quand la séquence a des groupes
          gestes: [...]
    faux: {sequences: [...]}
    inerte: {sequences: [{}, {arrivee: ...}]}            # sans gestes
    rattrapages:
      - sequences:
          - {reussie: false}
          - {arrivee: ..., reussie: true, gestes: [...]}
        bilan: false

« reussie » et « bilan » valent, si on ne les écrit pas, vrai pour le parfait, faux pour le toujours
faux et l'inerte ; un rattrapage les écrit toujours, le bilan seulement si l'épreuve en a un.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import yaml

from ease.cachees import lire_gestes
from ease.contrats.fiche_candidat import FicheCandidat
from ease.contrats.fiche_de_run import Configuration, Machine
from ease.epreuves import (
    EnvironnementEpreuve,
    EpreuveChargee,
    ResultatEpreuve,
    lancer_epreuves,
    lire_resultats_epreuves,
)
from ease.executeur import Consommation, Outils
from ease.jouet import ARRIVEES_JOUET, GESTES_EPREUVE_JOUET, Actions, ClasseurJouet, epreuve_jouet
from ease.temoins import REPETITIONS, fiche_temoin
from ease.verification import verifier

FICHIER_TEMOINS = "temoins.yaml"


@dataclass(frozen=True)
class SequenceJouee:
    """Une séquence d'un parcours : les arrivées attendues avant elle, dans l'ordre où elles se
    posent, les gestes, et si elle réussit."""

    arrivees: tuple[str, ...]
    gestes: Actions
    reussie: bool


@dataclass(frozen=True)
class Parcours:
    nom: str
    sequences: tuple[SequenceJouee, ...]
    bilan: bool | None
    """Le bilan réussi ou non ; None quand l'épreuve n'a pas de bilan."""

    @property
    def reussi(self) -> bool:
        return all(s.reussie for s in self.sequences) and self.bilan is not False


@dataclass(frozen=True)
class GestesEpreuve:
    """Les parcours des témoins sur une épreuve."""

    parfait: Parcours
    faux: Parcours
    inerte: Parcours
    rattrapages: tuple[Parcours, ...]


_PAR_DEFAUT = {"parfait": True, "faux": False, "inerte": False}


def _parcours(donnees: object, nom: str, epreuve: EpreuveChargee, erreurs: list[str]) -> Parcours | None:
    lieu = f"{epreuve.identifiant}, {nom}"
    deja = len(erreurs)
    defaut = _PAR_DEFAUT.get(nom.split(" ")[0])
    if not isinstance(donnees, dict) or not set(cast(dict[str, Any], donnees)) <= {"sequences", "bilan"}:
        erreurs.append(f"{lieu} : les clés sequences et bilan sont attendues")
        return None
    valeurs = cast(dict[str, Any], donnees)
    sequences_lues = valeurs.get("sequences")
    if not isinstance(sequences_lues, list) or len(cast(list[Any], sequences_lues)) != len(epreuve.sequences):
        erreurs.append(f"{lieu} : une entrée par séquence, {len(epreuve.sequences)} en tout")
        return None
    sequences: list[SequenceJouee] = []
    for rang, entree in enumerate(cast(list[Any], sequences_lues), start=1):
        ici = f"{lieu}, séquence {rang}"
        if not isinstance(entree, dict) or not set(cast(dict[str, Any], entree)) <= {"arrivee", "gestes", "reussie"}:
            erreurs.append(f"{ici} : les clés arrivee, gestes et reussie sont attendues")
            continue
        champs = cast(dict[str, Any], entree)
        arrivee, reussie = champs.get("arrivee"), champs.get("reussie", defaut)
        lues = (
            [arrivee] if isinstance(arrivee, str) else cast(list[Any], arrivee) if isinstance(arrivee, list) else None
        )
        if arrivee is not None and rang == 1:
            erreurs.append(f"{ici} : la première séquence part sans arrivée")
            continue
        if arrivee is not None and (lues is None or not all(isinstance(a, str) for a in lues)):
            erreurs.append(f"{ici} : arrivee est le nom d'un complément, ou la liste des compléments posés")
            continue
        if not isinstance(reussie, bool):
            erreurs.append(f"{ici} : reussie (vrai ou faux) est à écrire pour un rattrapage")
            continue
        try:
            gestes = lire_gestes(champs.get("gestes", []), ici)
        except ValueError as erreur:
            erreurs.append(str(erreur))
            continue
        sequences.append(SequenceJouee(tuple(str(a) for a in lues or ()), gestes, reussie))
    bilan = valeurs.get("bilan", None if epreuve.bilan is None else defaut)
    if epreuve.bilan is None and bilan is not None:
        erreurs.append(f"{lieu} : l'épreuve n'a pas de bilan")
    elif epreuve.bilan is not None and not isinstance(bilan, bool):
        erreurs.append(f"{lieu} : bilan (vrai ou faux) est à écrire pour un rattrapage")
    if len(sequences) != len(epreuve.sequences) or len(erreurs) > deja:
        return None
    return Parcours(nom, tuple(sequences), cast("bool | None", bilan))


def ecarts_gestes(epreuve: EpreuveChargee, gestes: GestesEpreuve) -> list[str]:
    """Ce que chaque témoin doit être, quoi que dise son parcours (règle 4 du BRIEF, pour une épreuve)."""
    erreurs: list[str] = []
    lieu = epreuve.identifiant
    if not gestes.parfait.reussi:
        erreurs.append(f"{lieu}, parfait : son parcours réussit l'épreuve, chaque séquence et le bilan")
    if any(s.reussie for s in gestes.faux.sequences) or gestes.faux.bilan:
        erreurs.append(f"{lieu}, faux : son parcours échoue à chaque séquence et au bilan")
    if gestes.inerte.reussi or any(s.gestes for s in gestes.inerte.sequences):
        erreurs.append(f"{lieu}, inerte : son parcours ne fait aucun geste et n'est pas réussi")
    if not any(s.gestes for s in gestes.faux.sequences):
        erreurs.append(f"{lieu}, faux : un témoin toujours faux fait des fautes, pas rien")
    attendues = [s.arrivees for s in gestes.parfait.sequences]
    for rattrapage in gestes.rattrapages:
        if [s.arrivees for s in rattrapage.sequences] == attendues:
            erreurs.append(f"{lieu}, {rattrapage.nom} : un rattrapage prend une autre branche que le parfait")
    poses = {c.poser for s in epreuve.sequences for c in s.cas if c.poser is not None}
    for parcours in (gestes.parfait, gestes.faux, gestes.inerte, *gestes.rattrapages):
        inconnues = sorted({a for s in parcours.sequences for a in s.arrivees} - poses)
        if inconnues:
            erreurs.append(f"{lieu}, {parcours.nom} : arrivée que l'épreuve ne pose jamais ({', '.join(inconnues)})")
    return erreurs


def gestes_epreuve(donnees: object, epreuve: EpreuveChargee) -> GestesEpreuve:
    """Les parcours des témoins d'une épreuve, dans la forme de son temoins.yaml ; ValueError avec tous
    les écarts."""
    erreurs: list[str] = []
    if not isinstance(donnees, dict) or not {"parfait", "faux", "inerte"} <= set(cast(dict[str, Any], donnees)):
        raise ValueError(f"{epreuve.identifiant} : les parcours parfait, faux et inerte sont attendus")
    valeurs = cast(dict[str, Any], donnees)
    inconnues = sorted(set(valeurs) - {"parfait", "faux", "inerte", "rattrapages"})
    if inconnues:
        erreurs.append(f"{epreuve.identifiant} : clés inconnues {', '.join(inconnues)}")
    parfait = _parcours(valeurs["parfait"], "parfait", epreuve, erreurs)
    faux = _parcours(valeurs["faux"], "faux", epreuve, erreurs)
    inerte = _parcours(valeurs["inerte"], "inerte", epreuve, erreurs)
    rattrapages_lus = valeurs.get("rattrapages", [])
    rattrapages: list[Parcours] = []
    if not isinstance(rattrapages_lus, list):
        erreurs.append(f"{epreuve.identifiant} : rattrapages est une liste de parcours")
    else:
        for rang, donnees_rattrapage in enumerate(cast(list[Any], rattrapages_lus), start=1):
            parcours = _parcours(donnees_rattrapage, f"rattrapage {rang}", epreuve, erreurs)
            if parcours is not None:
                rattrapages.append(parcours)
    if erreurs or parfait is None or faux is None or inerte is None:
        raise ValueError("\n".join(erreurs))
    gestes = GestesEpreuve(parfait, faux, inerte, tuple(rattrapages))
    erreurs = ecarts_gestes(epreuve, gestes)
    if erreurs:
        raise ValueError("\n".join(erreurs))
    return gestes


def lire_temoins_epreuve(dossier: Path, epreuve: EpreuveChargee) -> GestesEpreuve:
    """Les parcours des témoins, lus dans le temoins.yaml du dossier de l'épreuve."""
    donnees: object = yaml.safe_load((dossier / FICHIER_TEMOINS).read_text(encoding="utf-8"))
    return gestes_epreuve(donnees, epreuve)


@dataclass(frozen=True)
class TerrainEpreuves:
    """Où passent les témoins des épreuves : des épreuves d'une société, leur environnement, leurs parcours."""

    nom: str
    epreuves: list[EpreuveChargee]
    environnement: Callable[[], EnvironnementEpreuve]
    gestes: Mapping[str, GestesEpreuve]

    def __post_init__(self) -> None:
        identifiants = [e.identifiant for e in self.epreuves]
        if len(set(identifiants)) != len(identifiants):
            raise ValueError(f"terrain {self.nom} : une épreuve n'y figure qu'une fois")
        if sorted(self.gestes) != sorted(identifiants):
            raise ValueError(f"terrain {self.nom} : des parcours par épreuve, ni plus ni moins")
        sequences = [s.tache for e in self.epreuves for s in e.sequences]
        if len({t.identifiant for t in sequences}) != len(sequences):
            raise ValueError(f"terrain {self.nom} : une tâche de séquence ne sert qu'à une épreuve")
        if len({t.enonce for t in sequences}) != len(sequences):
            raise ValueError(f"terrain {self.nom} : deux séquences ont le même énoncé")

    def sequence(self, enonce: str) -> tuple[EpreuveChargee, int]:
        """L'épreuve et le rang, à partir de 0, de la séquence dont c'est l'énoncé, reçu seul ou après
        le préambule de l'environnement (executeur.enonce_donne)."""
        for epreuve in self.epreuves:
            for rang, sequence in enumerate(epreuve.sequences):
                if enonce == sequence.tache.enonce or enonce.endswith(f"\n\n{sequence.tache.enonce}"):
                    return epreuve, rang
        raise ValueError(f"terrain {self.nom} : énoncé d'aucune séquence")


class TemoinEpreuve(ABC):
    """Socle des témoins d'épreuve : aucun modèle, aucun prompt, aucune machine. Le parcours se
    choisit à la première séquence de chaque épreuve ; choisis garde, dans l'ordre, ceux qu'il a pris."""

    identifiant = ""
    nom = ""

    def __init__(self, terrain: TerrainEpreuves) -> None:
        self.terrain = terrain
        self.choisis: list[tuple[str, Parcours]] = []

    @abstractmethod
    def choisir(self, gestes: GestesEpreuve) -> Parcours: ...

    def epreuves(self) -> list[EpreuveChargee]:
        """Les épreuves du terrain que ce témoin joue : toutes, sauf pour un rattrapage."""
        return self.terrain.epreuves

    def executer(self, enonce: str, outils: Outils) -> Consommation:
        epreuve, rang = self.terrain.sequence(enonce)
        if rang == 0:
            self.choisis.append((epreuve.identifiant, self.choisir(self.terrain.gestes[epreuve.identifiant])))
        elif not self.choisis or self.choisis[-1][0] != epreuve.identifiant:
            raise RuntimeError(f"{epreuve.identifiant} : une séquence suivante sans la première")
        for outil, arguments in self.choisis[-1][1].sequences[rang].gestes:
            outils.appeler(outil, **arguments)
        return Consommation()

    @property
    def fiche(self) -> FicheCandidat:
        return fiche_temoin(self.identifiant, self.nom)

    @property
    def configuration(self) -> Configuration:
        return Configuration(modeles=[])

    @property
    def empreinte_prompts(self) -> str | None:
        return None

    @property
    def machine(self) -> Machine | None:
        return None


class TemoinParfaitEpreuves(TemoinEpreuve):
    identifiant, nom = "temoin_parfait_epreuves", "Témoin parfait, épreuves"

    def choisir(self, gestes: GestesEpreuve) -> Parcours:
        return gestes.parfait


class TemoinToujoursFauxEpreuves(TemoinEpreuve):
    identifiant, nom = "temoin_toujours_faux_epreuves", "Témoin toujours faux, épreuves"

    def choisir(self, gestes: GestesEpreuve) -> Parcours:
        return gestes.faux


class TemoinUneFoisSurDeuxEpreuves(TemoinEpreuve):
    """Le parcours parfait à une épreuve sur deux, l'inerte à l'autre : une épreuve entière, et non
    une séquence sur deux, qui ferait échouer chaque épreuve."""

    identifiant, nom = "temoin_une_fois_sur_deux_epreuves", "Témoin une fois sur deux, épreuves"

    def choisir(self, gestes: GestesEpreuve) -> Parcours:
        return gestes.parfait if len(self.choisis) % 2 == 0 else gestes.inerte


class TemoinInerteEpreuves(TemoinEpreuve):
    identifiant, nom = "temoin_inerte_epreuves", "Témoin inerte, épreuves"

    def choisir(self, gestes: GestesEpreuve) -> Parcours:
        return gestes.inerte


class TemoinRattrapage(TemoinEpreuve):
    """Le rang-ième rattrapage de chaque épreuve qui en a autant."""

    def __init__(self, terrain: TerrainEpreuves, rang: int) -> None:
        super().__init__(terrain)
        self.rang = rang
        self.identifiant = f"temoin_rattrapage_{rang + 1}"
        self.nom = f"Témoin de rattrapage {rang + 1}"

    def epreuves(self) -> list[EpreuveChargee]:
        return [e for e in self.terrain.epreuves if len(self.terrain.gestes[e.identifiant].rattrapages) > self.rang]

    def choisir(self, gestes: GestesEpreuve) -> Parcours:
        return gestes.rattrapages[self.rang]


def temoins_epreuves(terrain: TerrainEpreuves) -> list[TemoinEpreuve]:
    rattrapages = max((len(g.rattrapages) for g in terrain.gestes.values()), default=0)
    return [
        TemoinParfaitEpreuves(terrain),
        TemoinToujoursFauxEpreuves(terrain),
        TemoinUneFoisSurDeuxEpreuves(terrain),
        TemoinInerteEpreuves(terrain),
        *(TemoinRattrapage(terrain, rang) for rang in range(rattrapages)),
    ]


def jouer_epreuves(
    temoin: TemoinEpreuve, terrain: TerrainEpreuves, dossier_runs: Path, repetitions: int = REPETITIONS
) -> list[ResultatEpreuve]:
    """Les épreuves du témoin, chacune répétée, en un run d'épreuves écrit sur le disque, puis relu :
    le témoin passe par le même chemin que les candidats (ease.epreuves.lancer_epreuves)."""
    dossier = lancer_epreuves(
        candidat=temoin,
        environnement=terrain.environnement(),
        epreuves=temoin.epreuves(),
        controleur=verifier,
        repetitions=repetitions,
        nom_jeu=terrain.nom,
        dossier_runs=dossier_runs,
    )
    return lire_resultats_epreuves(dossier)


def ecarts_parcours(parcours: Parcours, resultat: ResultatEpreuve) -> list[str]:
    """Ce que le moteur a dit d'une épreuve, qui diffère de ce que le parcours attendait."""
    if resultat.erreur_technique:
        return ["interrompue par une erreur technique"]
    erreurs: list[str] = []
    for rang, (attendu, obtenu) in enumerate(zip(parcours.sequences, resultat.sequences, strict=True), start=1):
        if obtenu.arrivees != attendu.arrivees:
            erreurs.append(f"séquence {rang} : arrivée {_noms(obtenu.arrivees)}, attendue {_noms(attendu.arrivees)}")
        if obtenu.execution.reussie != attendu.reussie:
            dit = "réussie" if obtenu.execution.reussie else "en échec"
            erreurs.append(f"séquence {rang} : {dit}, attendue {'réussie' if attendu.reussie else 'en échec'}")
    bilan = None if resultat.bilan is None else all(c.score == 1 for c in resultat.bilan)
    if bilan != parcours.bilan:
        erreurs.append(f"bilan : {_dit(bilan)}, attendu {_dit(parcours.bilan)}")
    return erreurs


def _noms(arrivees: tuple[str, ...]) -> str:
    return ", ".join(arrivees) or "aucune"


def _dit(bilan: bool | None) -> str:
    return "absent" if bilan is None else "réussi" if bilan else "en échec"


def cas_non_couverts(terrain: TerrainEpreuves, resultats: Sequence[ResultatEpreuve]) -> list[str]:
    """Les cas d'arrivée qu'aucun passage n'a pris : personne ne les a vérifiés."""
    pris = {
        (r.epreuve, rang, numero) for r in resultats for rang, s in enumerate(r.sequences, start=1) for numero in s.cas
    }
    return [
        f"{epreuve.identifiant}, séquence {rang} : le cas {numero} ({cas.poser or 'rien'}) n'est pris par aucun témoin"
        for epreuve in terrain.epreuves
        for rang, sequence in enumerate(epreuve.sequences, start=1)
        for numero, cas in enumerate(sequence.cas, start=1)
        if (epreuve.identifiant, rang, numero) not in pris
    ]


@dataclass(frozen=True)
class PassageEpreuves:
    temoin: TemoinEpreuve
    resultats: tuple[ResultatEpreuve, ...]
    ecarts: tuple[str, ...]

    @property
    def taux(self) -> float:
        return sum(r.reussie for r in self.resultats) / len(self.resultats)


def passer_temoins_epreuves(
    terrain: TerrainEpreuves, dossier_runs: Path, repetitions: int = REPETITIONS
) -> tuple[list[PassageEpreuves], list[str]]:
    """Chaque témoin sur ses épreuves, et ce qui cloche : pour chaque passage, ce qu'il n'a pas fait
    comme prévu ; pour le terrain, les cas d'arrivée qu'aucun n'a pris."""
    passages: list[PassageEpreuves] = []
    for temoin in temoins_epreuves(terrain):
        resultats = jouer_epreuves(temoin, terrain, dossier_runs, repetitions)
        ecarts = [
            f"{temoin.identifiant}, {resultat.epreuve}, r{resultat.repetition} : {ecart}"
            for (epreuve, parcours), resultat in zip(temoin.choisis, resultats, strict=True)
            for ecart in ([] if epreuve == resultat.epreuve else ["épreuve jouée dans le désordre"])
            + ecarts_parcours(parcours, resultat)
        ]
        passages.append(PassageEpreuves(temoin, tuple(resultats), tuple(ecarts)))
    return passages, cas_non_couverts(terrain, [r for p in passages for r in p.resultats])


def terrain_epreuves_jouet() -> TerrainEpreuves:
    """L'épreuve jouet et ses parcours, sur le classeur qui sait poursuivre."""
    epreuve = epreuve_jouet()
    return TerrainEpreuves(
        "epreuves_jouet",
        [epreuve],
        lambda: ClasseurJouet(ARRIVEES_JOUET),
        {epreuve.identifiant: gestes_epreuve(GESTES_EPREUVE_JOUET, epreuve)},
    )
