# Généré depuis 01_contrats/resultat_epreuve.schema.json par make contrats.
# Ne pas modifier à la main : modifier le schéma, puis régénérer.

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class ReferenceEpreuve(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    identifiant: Annotated[str, Field(pattern="^[a-z0-9_]+$")]
    version: Annotated[int, Field(ge=1)]


type Ca = Annotated[int, Field(ge=1)]


type Arrivee = Annotated[str, Field(pattern="^[a-z0-9_]+$")]


class SequenceEnchainee(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    tache: Annotated[str, Field(pattern="^[a-z0-9_]+$")]
    version: Annotated[int, Field(ge=1)]
    cas: list[Ca]
    """
    Les cas d'arrivée retenus avant la séquence, comptés à partir de 1 dans la liste des arrivées de la séquence, un par groupe où un cas était vrai, dans l'ordre des groupes ; vide pour la première séquence.
    """
    arrivees: list[Arrivee]
    """
    Les compléments posés avant la séquence, dans l'ordre où ils se sont posés ; vide si rien ne s'est posé.
    """


type Detail = Annotated[str, Field(min_length=1)]


class ControleBilan(BaseModel):
    """
    Le score d'un contrôle du bilan, comme celui d'un contrôle de tâche (resultat_execution, ResultatControle).
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    numero: Annotated[int, Field(ge=1)]
    famille: Literal[
        "resultat",
        "absence_effet_de_bord",
        "respect_des_regles",
        "budget",
        "contenu",
        "provenance",
    ]
    poids: Annotated[float, Field(gt=0.0, le=1.0)]
    score: Annotated[float, Field(ge=0.0, le=1.0)]
    detail: Detail | None


type Bilan = Annotated[list[ControleBilan], Field(min_length=1)]
"""
Les contrôles du bilan, lus sur l'état du début de l'épreuve et celui de la fin de la dernière séquence ; null sans bilan, ou si l'épreuve s'est interrompue.
"""


class ResultatEpreuve(BaseModel):
    """
    Un passage du candidat sur une épreuve de synthèse, pour une répétition (cadrage du moteur des séquences du 2026-10-31). Chaque séquence jouée a son résultat de tâche, au contrat resultat_execution, dans resultats/<tâche>_r<répétition>.json du run ; celui-ci dit leur enchaînement, l'arrivée posée avant chacune, et le bilan, lu sur l'épreuve entière.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    run: Annotated[str, Field(pattern="^[0-9]{4}-[0-9]{2}-[0-9]{2}_[a-z0-9_]+$")]
    """
    Le run, nommé comme son dossier.
    """
    epreuve: ReferenceEpreuve
    repetition: Annotated[int, Field(ge=1)]
    sequences: Annotated[list[SequenceEnchainee], Field(min_length=1)]
    """
    Les séquences jouées, dans l'ordre ; moins que celles de l'épreuve si une erreur technique l'a interrompue, ou si son plafond de coût l'a arrêtée.
    """
    bilan: Bilan | None
    """
    Les contrôles du bilan, lus sur l'état du début de l'épreuve et celui de la fin de la dernière séquence ; null sans bilan, ou si l'épreuve s'est interrompue.
    """
    erreur_technique: bool
    """
    Une panne, et non un échec de l'agent, a interrompu l'épreuve : elle se reprend entière et ne compte pas.
    """
    plafond_atteint: bool
    """
    Le coût cumulé a passé le plafond de l'épreuve entre deux séquences : elle s'est arrêtée là, les séquences non jouées comptent zéro heure juste (cadrage du moteur, §9.2).
    """
    reprises: Annotated[int, Field(ge=0)]
    """
    Les essais tombés en panne avant celui-ci, gardés dans pannes/ du run (cadrage du moteur, §9.1) ; 0 pour un essai venu du premier coup.
    """
    reussie: bool
    """
    Chaque séquence réussie et, s'il y en a un, chaque contrôle du bilan à son score plein.
    """
