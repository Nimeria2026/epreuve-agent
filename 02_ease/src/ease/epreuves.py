"""Les épreuves de synthèse : lecture, règles, arrivées, enchaînement des séquences et note.

Cahier des charges de la v2, §4.6 (E27 à E30) ; cadrage du moteur des séquences du 2026-10-31.

Une épreuve se range dans un dossier à son nom : epreuve.yaml, au contrat epreuve, et une tâche
par fichier <identifiant>.yaml, au contrat de tâche, pour chacune de ses séquences et pour son
bilan. Une séquence est une tâche enchaînée : un agent neuf la joue comme une tâche, sur l'état
laissé par la précédente, et ses contrôles se lisent sur son état de début et de fin. Le bilan est
une tâche qu'aucun agent ne joue : ses contrôles se lisent sur l'épreuve entière, du début de la
première séquence à la fin de la dernière, pour ce qui peut se rattraper et pour la cohérence.

Avant chaque séquence après la première, l'horloge avance et une arrivée se pose : celle du premier
cas dont les conditions sont vraies, lues sur l'état du début de l'épreuve et celui de la fin de
la séquence précédente, et elle seule. Les conditions sont des vérifications du vocabulaire des
contrôles, sans juge : deux exécutions qui laissent le même état reçoivent la même arrivée.

L'emplacement des épreuves se décidera avec l'ADR d'organisation des tâches, après le constat
(décision 6 du cadrage) : ce module lit le dossier qu'on lui donne.
"""

from __future__ import annotations

import json
import math
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from functools import cache
from pathlib import Path
from typing import Any, Protocol

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError
from pydantic import TypeAdapter
from pydantic import ValidationError as ErreurPydantic

from ease.chargement import ContratInvalide, ecarts_schema, lire_donnees, racine_depot, valider_modele
from ease.contrats import resultat_epreuve as contrat
from ease.contrats.epreuve import Epreuve
from ease.contrats.fiche_de_run import ArriveeDuJeu, EpreuveDuJeu, JeuEpreuves, JugeDuRun
from ease.contrats.resultat_execution import ResultatControle, ResultatExecution
from ease.contrats.tache import JugeRequis, Tache, Verification
from ease.empreintes import empreinte_json
from ease.etat_pme import Instantane
from ease.executeur import (
    Candidat,
    Controleur,
    Environnement,
    ecrire_contrat,
    executer_une_fois,
    fiche_de_run_neuve,
    interrompre_fiche,
    nouveau_dossier_de_run,
    terminer_fiche,
)
from ease.fiches import (
    lire_fiche_de_run,
    lire_resultat,
    lire_resultat_epreuve,
    regles_fiche_de_run,
    regles_resultat,
    regles_resultat_epreuve,
)
from ease.taches import lire_tache, societe_de
from ease.verification import conditions_remplies

FICHIER_EPREUVE = "epreuve.yaml"


class EpreuveInvalide(ContratInvalide):
    """Une épreuve ne respecte pas son contrat, ou ses séquences les règles du moteur."""


@dataclass(frozen=True)
class Cas:
    """Un cas d'arrivée : ses conditions, aucune pour le « sinon », le complément qu'il pose et son
    groupe ; None est le groupe des cas sans groupe."""

    conditions: tuple[Verification, ...]
    poser: str | None
    groupe: str | None = None


@dataclass(frozen=True)
class SequenceEpreuve:
    tache: Tache
    horloge: datetime
    cas: tuple[Cas, ...]
    """Les cas d'arrivée lus avant la séquence, dans l'ordre ; aucun pour la première."""

    @property
    def groupes(self) -> dict[str | None, list[tuple[int, Cas]]]:
        """Les cas par groupe, comptés à partir de 1 dans la liste entière, les groupes dans l'ordre
        où ils paraissent."""
        groupes: dict[str | None, list[tuple[int, Cas]]] = {}
        for numero, cas in enumerate(self.cas, start=1):
            groupes.setdefault(cas.groupe, []).append((numero, cas))
        return groupes


@dataclass(frozen=True)
class EpreuveChargee:
    """Une épreuve lue, ses séquences et son bilan typés, ses règles vérifiées."""

    modele: Epreuve
    sequences: tuple[SequenceEpreuve, ...]
    bilan: Tache | None

    @property
    def identifiant(self) -> str:
        return self.modele.identifiant

    @property
    def societe(self) -> str:
        return societe_de(self.sequences[0].tache)

    @property
    def etat_initial(self) -> str:
        return self.sequences[0].tache.etat_initial

    @property
    def plafond_dollars(self) -> float:
        """Le plafond de coût de l'épreuve entière (cadrage, §9.2) : celui qu'elle déclare, sinon la
        somme des plafonds de ses séquences."""
        if self.modele.cout_max_dollars is not None:
            return self.modele.cout_max_dollars
        return math.fsum(s.tache.budget.cout_max_dollars for s in self.sequences)


@cache
def _validateur_verification() -> Draft202012Validator:
    """Le schéma d'une vérification, pris dans le contrat de tâche."""
    chemin = racine_depot() / "01_contrats" / "tache.schema.json"
    schema: dict[str, Any] = json.loads(chemin.read_text(encoding="utf-8"))
    return Draft202012Validator(
        {"$defs": schema["$defs"], "$ref": "#/$defs/Verification"}, format_checker=Draft202012Validator.FORMAT_CHECKER
    )


_VERIFICATION: TypeAdapter[Verification] = TypeAdapter(Verification)


def lire_condition(donnees: Mapping[str, Any]) -> tuple[Verification | None, list[str]]:
    """Une condition d'arrivée typée, ou ses écarts au contrat de tâche ; le juge en est exclu."""
    iterer: Callable[[Any], Iterator[Any]] = _validateur_verification().iter_errors  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    erreurs: list[ValidationError] = list(iterer(dict(donnees)))
    if erreurs:
        return None, [f"« {donnees.get('type')} » n'est pas une vérification du contrat de tâche"]
    try:
        verification = _VERIFICATION.validate_python(dict(donnees))
    except ErreurPydantic as erreur:
        return None, [str(e["msg"]) for e in erreur.errors()]
    if isinstance(verification, JugeRequis):
        return None, ["une condition d'arrivée se lit sans juge : le même état reçoit toujours la même arrivée"]
    return verification, []


def ecarts_epreuve(epreuve: Epreuve, taches: Mapping[str, Tache]) -> list[str]:
    """Les règles du moteur que JSON Schema ne sait pas exprimer (cadrage, §6)."""
    erreurs: list[str] = []
    noms = [s.tache for s in epreuve.sequences]
    doubles = sorted({n for n in noms if noms.count(n) > 1})
    if doubles:
        erreurs.append(f"sequences : une tâche ne se joue qu'une fois par épreuve ({', '.join(doubles)})")
    if epreuve.bilan is not None and epreuve.bilan in noms:
        erreurs.append(f"bilan : {epreuve.bilan} est aussi une séquence ; aucun agent ne joue le bilan")
    for rang, sequence in enumerate(epreuve.sequences, start=1):
        lieu = f"sequences/{rang}"
        if rang == 1 and sequence.arrivees:
            erreurs.append(f"{lieu} : la première séquence part de l'état de sa tâche, sans arrivée")
        if rang > 1 and sequence.horloge <= epreuve.sequences[rang - 2].horloge:
            erreurs.append(f"{lieu} : l'horloge ne recule pas et ne s'arrête pas ({sequence.horloge.isoformat()})")
        cas = sequence.arrivees or []
        for numero, arrivee in enumerate(cas, start=1):
            suivants = [c for c in cas[numero:] if c.groupe == arrivee.groupe]
            if arrivee.si is None and suivants:
                groupe = "" if arrivee.groupe is None else f" du groupe {arrivee.groupe}"
                erreurs.append(
                    f"{lieu}/arrivees/{numero} : un cas sans condition sert de « sinon »{groupe} et vient en dernier"
                )
        tache = taches.get(sequence.tache)
        if tache is not None and rang > 1 and tache.complement is not None:
            erreurs.append(f"{lieu} : {tache.identifiant} poursuit l'épreuve, ce qui arrive se pose par une arrivée")
    lues = [taches[n] for n in [*noms, epreuve.bilan] if n is not None and n in taches]
    societes = sorted({societe_de(t) for t in lues})
    if len(societes) > 1:
        erreurs.append(f"les tâches de l'épreuve viennent de {len(societes)} sociétés ({', '.join(societes)})")
    etats = sorted({t.etat_initial for t in lues})
    if len(etats) > 1:
        erreurs.append(f"les tâches de l'épreuve partent de {len(etats)} états ({', '.join(etats)})")
    return erreurs


def assembler_epreuve(epreuve: Epreuve, taches: Mapping[str, Tache]) -> tuple[EpreuveChargee | None, list[str]]:
    """Une épreuve et ses tâches, par identifiant, assemblées : ses conditions typées, ses règles
    vérifiées. Rend l'épreuve, ou None et tous les écarts ; une tâche absente n'est pas un écart ici,
    lire_epreuve le signale."""
    erreurs: list[str] = []
    sequences: list[SequenceEpreuve] = []
    for rang, sequence in enumerate(epreuve.sequences, start=1):
        cas: list[Cas] = []
        for numero, arrivee in enumerate(sequence.arrivees or [], start=1):
            conditions: list[Verification] = []
            for indice, donnees_condition in enumerate(arrivee.si or [], start=1):
                condition, ecarts = lire_condition(donnees_condition)
                erreurs += [f"sequences/{rang}/arrivees/{numero}/si/{indice} : {e}" for e in ecarts]
                if condition is not None:
                    conditions.append(condition)
            cas.append(Cas(tuple(conditions), arrivee.poser, arrivee.groupe))
        if sequence.tache in taches:
            sequences.append(SequenceEpreuve(taches[sequence.tache], sequence.horloge, tuple(cas)))
    erreurs += ecarts_epreuve(epreuve, taches)
    manque = len(sequences) < len(epreuve.sequences) or (epreuve.bilan is not None and epreuve.bilan not in taches)
    if erreurs or manque:
        return None, erreurs
    bilan = None if epreuve.bilan is None else taches[epreuve.bilan]
    return EpreuveChargee(epreuve, tuple(sequences), bilan), []


def lire_epreuve(dossier: Path) -> EpreuveChargee:
    """Lit une épreuve, ses séquences et son bilan, ou lève EpreuveInvalide avec tous les écarts."""
    chemin = dossier / FICHIER_EPREUVE
    donnees = lire_donnees(chemin)
    erreurs = ecarts_schema("epreuve", donnees)
    if erreurs:
        raise EpreuveInvalide(chemin, erreurs)
    try:
        epreuve = valider_modele(chemin, Epreuve, donnees)
    except ContratInvalide as erreur:
        raise EpreuveInvalide(chemin, erreur.erreurs) from erreur
    taches: dict[str, Tache] = {}
    for identifiant in [*(s.tache for s in epreuve.sequences), *([epreuve.bilan] if epreuve.bilan else [])]:
        fichier = dossier / f"{identifiant}.yaml"
        if not fichier.is_file():
            erreurs.append(f"{identifiant} : tâche introuvable à côté de l'épreuve ({fichier.name})")
            continue
        try:
            taches[identifiant] = lire_tache(fichier)
        except ContratInvalide as erreur:
            erreurs += [f"{identifiant} : {e}" for e in erreur.erreurs]
    if epreuve.identifiant != dossier.name:
        erreurs.append(f"identifiant : « {epreuve.identifiant} » diffère du nom du dossier « {dossier.name} »")
    assemblee, ecarts = assembler_epreuve(epreuve, taches)
    erreurs += ecarts
    if erreurs or assemblee is None:
        raise EpreuveInvalide(chemin, erreurs)
    return assemblee


def arrivees_retenues(
    sequence: SequenceEpreuve, debut_epreuve: Instantane, fin_precedente: Instantane
) -> tuple[tuple[int, ...], tuple[str, ...]]:
    """Les cas retenus avant une séquence, comptés à partir de 1, et les compléments qu'ils posent :
    dans chaque groupe, le premier cas vrai, et lui seul ; les groupes dans l'ordre où ils
    paraissent. Un groupe dont aucun cas n'est vrai ne pose rien."""
    retenus: list[int] = []
    poses: list[str] = []
    for groupe in sequence.groupes.values():
        for numero, cas in groupe:
            if not cas.conditions or conditions_remplies(cas.conditions, debut_epreuve, fin_precedente)[0]:
                retenus.append(numero)
                if cas.poser is not None:
                    poses.append(cas.poser)
                break
    return tuple(retenus), tuple(poses)


class EnvironnementEpreuve(Environnement, Protocol):
    """Un environnement qui sait poursuivre l'état d'une séquence à la suivante : la PME, ou le
    classeur jouet pour les tests du moteur."""

    def ouvrir(self, tache: Tache, horloge: datetime | None = None) -> None:
        """Remet l'état à zéro, complément de la tâche compris, écrit l'horloge si elle est donnée,
        puis prépare les services de la tâche."""
        ...

    def poursuivre(self, tache: Tache, horloge: datetime, arrivees: Sequence[str] = ()) -> None:
        """Garde l'état laissé par la séquence précédente, avance l'horloge, pose les arrivées dans
        l'ordre, puis prépare les services de la tâche."""
        ...

    def empreinte_arrivee(self, nom: str) -> str: ...


@dataclass(frozen=True)
class ResultatSequence:
    execution: ResultatExecution
    cas: tuple[int, ...]
    """Les cas d'arrivée retenus avant la séquence, à partir de 1, un par groupe où un cas était
    vrai ; aucun pour la première."""
    arrivees: tuple[str, ...]
    """Les compléments posés avant la séquence, dans l'ordre ; aucun si rien ne s'est posé."""


@dataclass(frozen=True)
class ResultatEpreuve:
    """Un passage du candidat sur une épreuve, pour une répétition."""

    epreuve: str
    version: int
    repetition: int
    sequences: tuple[ResultatSequence, ...]
    bilan: tuple[ResultatControle, ...] | None
    """Les contrôles du bilan, lus sur l'épreuve entière ; None sans bilan, ou si l'épreuve s'est
    interrompue."""
    erreur_technique: bool
    """Une panne, et non un échec de l'agent, a interrompu l'épreuve : elle se reprend entière."""
    plafond_atteint: bool = False
    """Le coût cumulé a passé le plafond de l'épreuve entre deux séquences : elle s'est arrêtée là."""
    reprises: int = 0
    """Les essais tombés en panne avant celui-ci (lancer_epreuves)."""

    @property
    def score_bilan(self) -> float | None:
        return None if self.bilan is None else math.fsum(c.poids * c.score for c in self.bilan)

    @property
    def reussie(self) -> bool:
        """Chaque séquence réussie, et le bilan s'il y en a un : tous ses contrôles à 1."""
        return (
            not self.erreur_technique
            and not self.plafond_atteint
            and all(s.execution.reussie for s in self.sequences)
            and all(c.score == 1 for c in self.bilan or ())
        )


def executer_epreuve(
    candidat: Candidat,
    environnement: EnvironnementEpreuve,
    epreuve: EpreuveChargee,
    controleur: Controleur,
    run: str,
    repetition: int,
    dossier_run: Path,
) -> ResultatEpreuve:
    """Une épreuve : la première séquence sur un état neuf, chacune des suivantes sur l'état
    laissé par la précédente, l'horloge avancée et les arrivées retenues posées ; puis le bilan, sur
    l'épreuve entière. Une séquence arrêtée (budget, contexte, délai) n'arrête pas l'épreuve, la
    journée continue ; une erreur technique l'interrompt, et l'épreuve se reprend entière. Entre deux
    séquences, le coût cumulé se compare au plafond de l'épreuve : au-delà, elle s'arrête, et le
    bilan se lit sur ce qu'elle a laissé (cadrage, §9.2). Un coût inconnu ne se compare pas."""
    debut: list[Instantane] = []

    def ouvrir_la_premiere(sequence: SequenceEpreuve) -> Callable[[], None]:
        def ouvrir() -> None:
            environnement.ouvrir(sequence.tache, sequence.horloge)
            debut.append(environnement.etat())

        return ouvrir

    def poursuivre(sequence: SequenceEpreuve, arrivees: tuple[str, ...]) -> Callable[[], None]:
        return lambda: environnement.poursuivre(sequence.tache, sequence.horloge, arrivees)

    resultats: list[ResultatSequence] = []
    fin: Instantane | None = None
    plafond_atteint = False
    for sequence in epreuve.sequences:
        cas: tuple[int, ...] = ()
        arrivees: tuple[str, ...] = ()
        if fin is None:
            ouverture = ouvrir_la_premiere(sequence)
        else:
            cas, arrivees = arrivees_retenues(sequence, debut[0], fin)
            ouverture = poursuivre(sequence, arrivees)
        execution = executer_une_fois(
            candidat, environnement, sequence.tache, controleur, run, repetition, dossier_run, ouverture=ouverture
        )
        fin = environnement.etat()
        resultats.append(ResultatSequence(execution, cas, arrivees))
        if execution.arret == "erreur_technique":
            return _resultat(epreuve, repetition, resultats, None, erreur_technique=True)
        couts = [r.execution.cout_dollars for r in resultats]
        connus = [c for c in couts if not isinstance(c, str)]
        reste = len(resultats) < len(epreuve.sequences)
        if reste and len(connus) == len(couts) and math.fsum(connus) > epreuve.plafond_dollars:
            plafond_atteint = True
            break
    bilan: tuple[ResultatControle, ...] | None = None
    if epreuve.bilan is not None and fin is not None:
        scores = controleur(epreuve.bilan, debut[0], fin)
        if len(scores) != len(epreuve.bilan.controles):
            raise ValueError(f"le contrôleur rend {len(scores)} scores pour {len(epreuve.bilan.controles)} contrôles")
        bilan = tuple(
            ResultatControle(numero=numero, famille=controle.famille, poids=controle.poids, score=score, detail=texte)
            for numero, (controle, (score, texte)) in enumerate(
                zip(epreuve.bilan.controles, scores, strict=True), start=1
            )
        )
    return _resultat(epreuve, repetition, resultats, bilan, erreur_technique=False, plafond_atteint=plafond_atteint)


def _resultat(
    epreuve: EpreuveChargee,
    repetition: int,
    sequences: list[ResultatSequence],
    bilan: tuple[ResultatControle, ...] | None,
    erreur_technique: bool,
    plafond_atteint: bool = False,
) -> ResultatEpreuve:
    return ResultatEpreuve(
        epreuve=epreuve.identifiant,
        version=epreuve.modele.version,
        repetition=repetition,
        sequences=tuple(sequences),
        bilan=bilan,
        erreur_technique=erreur_technique,
        plafond_atteint=plafond_atteint,
    )


@dataclass(frozen=True)
class NoteEpreuve:
    """La note d'une épreuve, en heures (E29) : les heures de grille faites justes, sur celles de
    l'épreuve."""

    heures_justes: float
    heures: float

    @property
    def part(self) -> float:
        return self.heures_justes / self.heures


def noter_epreuve(resultat: ResultatEpreuve, heures: Mapping[str, float]) -> NoteEpreuve:
    """Chaque séquence notée comme une tâche, sur ses contrôles, pèse ses heures de grille : heures
    donne celles de chaque séquence de l'épreuve, par identifiant de tâche, et leur somme fait les
    heures de l'épreuve. Une séquence que le plafond de coût a empêchée compte zéro heure juste. Le
    bilan se lit à part (ResultatEpreuve.reussie), les fautes graves aussi, jamais dans la moyenne.
    Une épreuve interrompue par une panne ne se note pas : elle se reprend."""
    if resultat.erreur_technique:
        raise ValueError(f"{resultat.epreuve} : interrompue par une erreur technique, elle se reprend entière")
    for identifiant, valeur in heures.items():
        if not valeur > 0:
            raise ValueError(f"{resultat.epreuve} : la séquence {identifiant} n'a pas de durée de grille")
    justes: list[float] = []
    for sequence in resultat.sequences:
        identifiant = sequence.execution.tache.identifiant
        if identifiant not in heures:
            raise ValueError(f"{resultat.epreuve} : la séquence {identifiant} n'a pas de durée de grille")
        justes.append(sequence.execution.score * heures[identifiant])
    return NoteEpreuve(math.fsum(justes), math.fsum(heures.values()))


# ----- le run d'épreuves sur le disque -----

DOSSIER_EPREUVES = "epreuves"
"""Dans le dossier du run, un résultat d'épreuve par épreuve et par répétition, à côté de resultats/
où chaque séquence jouée a son résultat de tâche."""


def empreinte_epreuve(epreuve: EpreuveChargee) -> str:
    """L'empreinte de l'épreuve, sans son auteur, qui ne change rien à ce qu'elle demande (ADR 0015, point 6)."""
    return empreinte_json(epreuve.modele.model_dump(mode="json", exclude_none=True, exclude={"auteur"}))


def taches_des_epreuves(epreuves: Sequence[EpreuveChargee]) -> list[Tache]:
    """Les séquences et les bilans des épreuves, dans l'ordre : le jeu de tâches d'un run d'épreuves."""
    return [t for e in epreuves for t in [*(s.tache for s in e.sequences), *([e.bilan] if e.bilan else [])]]


def _jeu_epreuves(epreuves: Sequence[EpreuveChargee], environnement: EnvironnementEpreuve) -> JeuEpreuves:
    return JeuEpreuves(
        epreuves=[
            EpreuveDuJeu(
                identifiant=e.identifiant,
                version=e.modele.version,
                empreinte=empreinte_epreuve(e),
                sequences=[s.tache.identifiant for s in e.sequences],
                bilan=None if e.bilan is None else e.bilan.identifiant,
                arrivees=[
                    ArriveeDuJeu(nom=nom, empreinte=environnement.empreinte_arrivee(nom))
                    for nom in sorted({c.poser for s in e.sequences for c in s.cas if c.poser is not None})
                ],
            )
            for e in epreuves
        ]
    )


def contrat_du_resultat(resultat: ResultatEpreuve, run: str) -> contrat.ResultatEpreuve:
    """Le résultat d'épreuve tel qu'il s'écrit dans le run."""
    return contrat.ResultatEpreuve(
        run=run,
        epreuve=contrat.ReferenceEpreuve(identifiant=resultat.epreuve, version=resultat.version),
        repetition=resultat.repetition,
        sequences=[
            contrat.SequenceEnchainee(
                tache=s.execution.tache.identifiant,
                version=s.execution.tache.version,
                cas=list(s.cas),
                arrivees=list(s.arrivees),
            )
            for s in resultat.sequences
        ],
        bilan=None
        if resultat.bilan is None
        else [contrat.ControleBilan.model_validate(c.model_dump()) for c in resultat.bilan],
        erreur_technique=resultat.erreur_technique,
        plafond_atteint=resultat.plafond_atteint,
        reprises=resultat.reprises,
        reussie=resultat.reussie,
    )


REPRISES = 2
"""Les reprises d'un essai tombé en panne, au plus (cadrage du moteur, §9.1)."""

PAUSE_AVANT_REPRISE_S = 15 * 60.0
"""La pause avant chaque reprise : les pannes d'un fournisseur viennent en grappes."""

DOSSIER_PANNES = "pannes"
"""Dans le dossier du run, un dossier par essai tombé en panne, <épreuve>_r<k>_p<n>, avec ses
journaux, les résultats de ses séquences jouées et resultat_epreuve.json."""


def _ecrire_essai(dossier: Path, resultat: ResultatEpreuve) -> None:
    """Les résultats des séquences jouées d'un essai, dans resultats/ du dossier."""
    for sequence in resultat.sequences:
        nom = f"{sequence.execution.tache.identifiant}_r{resultat.repetition}.json"
        ecrire_contrat(dossier / "resultats" / nom, "resultat_execution", sequence.execution, regles_resultat)


def _garder_la_panne(dossier: Path, resultat: ResultatEpreuve, run: str, numero: int) -> None:
    """Range l'essai en panne dans pannes/ : ses journaux y passent, rien ne se perd, et la
    reprise trouve journaux/ libres pour les siens."""
    panne = dossier / DOSSIER_PANNES / f"{resultat.epreuve}_r{resultat.repetition}_p{numero}"
    for partie in ("resultats", "journaux"):
        (panne / partie).mkdir(parents=True)
    for sequence in resultat.sequences:
        nom = f"{sequence.execution.tache.identifiant}_r{resultat.repetition}"
        for journal in (dossier / "journaux").iterdir():
            if journal.name == f"{nom}.jsonl" or journal.name.startswith(f"{nom}_"):
                journal.rename(panne / "journaux" / journal.name)
    _ecrire_essai(panne, resultat)
    ecrire_contrat(
        panne / "resultat_epreuve.json", "resultat_epreuve", contrat_du_resultat(resultat, run), regles_resultat_epreuve
    )


def lancer_epreuves(
    *,
    candidat: Candidat,
    environnement: EnvironnementEpreuve,
    epreuves: Sequence[EpreuveChargee],
    controleur: Controleur,
    repetitions: int,
    nom_jeu: str,
    dossier_runs: Path | None = None,
    juge: JugeDuRun | None = None,
    reprises: int = REPRISES,
    pause_secondes: float = PAUSE_AVANT_REPRISE_S,
    attendre: Callable[[float], None] = time.sleep,
) -> Path:
    """Lance le candidat sur chaque épreuve, repetitions fois, et renvoie le dossier du run : la
    fiche de run, qui nomme les épreuves, leurs séquences, leurs bilans et les empreintes de leurs
    arrivées ; le résultat de chaque séquence jouée dans resultats/, celui de chaque épreuve dans
    epreuves/, les journaux dans journaux/.

    Un essai tombé en panne se range dans pannes/ et se reprend du début, après une pause, reprises
    fois au plus (cadrage du moteur, §9.1) ; seule une erreur technique le fait reprendre, jamais un
    échec de l'agent. Après la dernière reprise en panne, l'essai manque : rien ne s'écrit pour lui
    dans epreuves/, et l'épreuve attend un nouveau run."""
    debut, identifiant, dossier = nouveau_dossier_de_run(
        dossier_runs or racine_depot() / "99_local" / "runs", candidat.fiche.identifiant
    )
    for partie in ("resultats", "journaux", DOSSIER_EPREUVES):
        (dossier / partie).mkdir()
    taches = taches_des_epreuves(epreuves)
    fiche = fiche_de_run_neuve(identifiant, debut, candidat, environnement, taches, repetitions, nom_jeu, juge)
    fiche = fiche.model_copy(update={"jeu_epreuves": _jeu_epreuves(epreuves, environnement)})
    chemin_fiche = dossier / "fiche_de_run.json"
    ecrire_contrat(chemin_fiche, "fiche_de_run", fiche, regles_fiche_de_run)
    try:
        for epreuve in epreuves:
            for repetition in range(1, repetitions + 1):
                for tentative in range(reprises + 1):
                    resultat = executer_epreuve(
                        candidat, environnement, epreuve, controleur, identifiant, repetition, dossier
                    )
                    if not resultat.erreur_technique:
                        resultat = replace(resultat, reprises=tentative)
                        _ecrire_essai(dossier, resultat)
                        ecrire_contrat(
                            dossier / DOSSIER_EPREUVES / f"{epreuve.identifiant}_r{repetition}.json",
                            "resultat_epreuve",
                            contrat_du_resultat(resultat, identifiant),
                            regles_resultat_epreuve,
                        )
                        break
                    _garder_la_panne(dossier, resultat, identifiant, tentative + 1)
                    if tentative < reprises:
                        attendre(pause_secondes)
    except BaseException as interruption:
        interrompre_fiche(chemin_fiche, fiche, interruption)
        raise
    terminer_fiche(chemin_fiche, fiche, candidat)
    return dossier


def _relire(chemin: Path, dossier: Path, repetition: int) -> ResultatEpreuve:
    """Un résultat d'épreuve et ceux de ses séquences, lus dans dossier ; refusé s'ils ne s'accordent pas."""
    lu = lire_resultat_epreuve(chemin)
    sequences = tuple(
        ResultatSequence(
            lire_resultat(dossier / "resultats" / f"{s.tache}_r{repetition}.json"), tuple(s.cas), tuple(s.arrivees)
        )
        for s in lu.sequences
    )
    bilan = None if lu.bilan is None else tuple(ResultatControle.model_validate(c.model_dump()) for c in lu.bilan)
    relu = ResultatEpreuve(
        lu.epreuve.identifiant,
        lu.epreuve.version,
        repetition,
        sequences,
        bilan,
        lu.erreur_technique,
        lu.plafond_atteint,
        lu.reprises,
    )
    if relu.reussie != lu.reussie:
        raise ContratInvalide(chemin, ["reussie : ne s'accorde pas avec les résultats des séquences et le bilan"])
    return relu


def lire_pannes(dossier_run: Path) -> list[ResultatEpreuve]:
    """Les essais tombés en panne d'un run, relus de pannes/, pour en compter le nombre et le coût."""
    pannes = dossier_run / DOSSIER_PANNES
    if not pannes.is_dir():
        return []
    resultats: list[ResultatEpreuve] = []
    for dossier in sorted(pannes.iterdir()):
        repetition = int(dossier.name.rsplit("_r", 1)[1].split("_p", 1)[0])
        resultats.append(_relire(dossier / "resultat_epreuve.json", dossier, repetition))
    return resultats


def lire_resultats_epreuves(dossier_run: Path) -> list[ResultatEpreuve]:
    """Les résultats d'épreuve d'un run, relus du disque avec ceux de leurs séquences, dans l'ordre
    des épreuves de la fiche puis des répétitions ; un résultat qui ne s'accorde pas avec ceux de ses
    séquences est refusé."""
    fiche = lire_fiche_de_run(dossier_run / "fiche_de_run.json")
    if fiche.jeu_epreuves is None:
        raise ValueError(f"{dossier_run.name} n'est pas un run d'épreuves")
    resultats: list[ResultatEpreuve] = []
    for epreuve in fiche.jeu_epreuves.epreuves:
        for repetition in range(1, fiche.repetitions + 1):
            chemin = dossier_run / DOSSIER_EPREUVES / f"{epreuve.identifiant}_r{repetition}.json"
            if not chemin.is_file():
                continue
            relu = _relire(chemin, dossier_run, repetition)
            resultats.append(relu)
    return resultats
