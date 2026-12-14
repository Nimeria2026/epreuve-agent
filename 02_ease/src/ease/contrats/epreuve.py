# Généré depuis 01_contrats/epreuve.schema.json par make contrats.
# Ne pas modifier à la main : modifier le schéma, puis régénérer.

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

type RelueParItem = Annotated[str, Field(min_length=1)]


class Auteur(BaseModel):
    """
    Qui a écrit l'épreuve, qui l'a reprise et qui l'a relue (E21 ; ADR 0015, point 6). Jamais donné à l'agent mesuré, qui ne reçoit que l'énoncé, et jamais dans l'empreinte du jeu : il ne change rien à ce qui est demandé. Absent pour ce qui précède la v2.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    ecrite_par: Annotated[str, Field(min_length=1)]
    """
    Le modèle ou la personne qui l'a écrite, version comprise : « Claude (Opus 5.5) », « GLM-5.3 Flash ».
    """
    reprise_par: Annotated[str | None, Field(min_length=1)] = None
    """
    Son seul repreneur, celui que nomme la ligne « Reprise par » de l'en-tête. Absent si personne ne l'a reprise.
    """
    relue_par: list[RelueParItem] | None = None
    """
    Ses relecteurs, dans l'ordre où ils l'ont relue : « Beam Free », « Alexandre ».
    """


class Arrivee(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    si: Annotated[list[dict[str, Any]] | None, Field(min_length=1)] = None
    """
    Le cas est vrai si toutes ses conditions le sont. Absent : le cas sert de « sinon », et ne peut venir qu'en dernier. Chaque condition est une vérification du vocabulaire des contrôles (tache.schema.json, $defs/Verification), sans juge, lue sur l'état du début de l'épreuve et celui de la fin de la séquence précédente. EASE la vérifie au chargement contre le contrat de tâche (ease.epreuves) : un renvoi d'un schéma à l'autre dupliquerait le code généré des vérifications.
    """
    poser: Annotated[str | None, Field(pattern="^[a-z0-9_]+$")] = None
    """
    Le complément d'état qui se pose, comme celui d'une tâche : ses fichiers s'ajoutent à l'état, ou remplacent ceux de même chemin. Absent : rien ne se pose.
    """
    groupe: Annotated[str | None, Field(pattern="^[a-z0-9_]+$")] = None
    """
    Le groupe du cas, pour une séquence où plusieurs réponses arrivent sans dépendre l'une de l'autre, comme à midi d'une journée : chaque groupe pose son premier cas vrai, et un groupe d'un seul cas sans condition se pose toujours (plan d'écriture de la v2, §8, P4). Absent : le groupe des cas sans groupe.
    """


class Sequence(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    tache: Annotated[str, Field(pattern="^[a-z0-9_]+$")]
    """
    L'identifiant de la tâche que joue la séquence. Seule la première peut avoir un complément d'état.
    """
    horloge: AwareDatetime
    """
    La date et l'heure de la séquence, avec leur fuseau ; elles s'écrivent dans entreprise/horloge.yaml avant que les services ne démarrent.
    """
    arrivees: list[Arrivee] | None = None
    """
    Les cas lus dans l'ordre avant la séquence. Ils se rangent par groupe : dans chaque groupe, le premier cas vrai se pose, et lui seul ; les groupes se posent dans l'ordre où ils paraissent. Sans groupe, tous les cas forment un seul groupe. Absent pour la première séquence.
    """


class Epreuve(BaseModel):
    """
    Une épreuve de synthèse (cahier des charges de la v2, §4.6 ; cadrage du moteur des séquences du 2026-10-31) : des séquences jouées l'une après l'autre sur le même état de la société, chacune une tâche du contrat de tâche, rangée à côté de l'épreuve. La première part de l'état de sa tâche, complément compris ; avant chacune des suivantes, l'horloge avance et une arrivée se pose, sans rien effacer. Un agent neuf joue chaque séquence. Les contrôles de chaque séquence se lisent sur son état de début et de fin ; ceux du bilan, sur l'épreuve entière.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    identifiant: Annotated[str, Field(pattern="^[a-z0-9_]+$")]
    version: Annotated[int, Field(ge=1)]
    forme: Literal["affaire", "journee"]
    """
    affaire : un seul dossier qui traverse les services, de la demande à sa résolution ; journee : une journée de travail de l'entreprise, des affaires sans lien à leur fréquence réelle.
    """
    sequences: Annotated[list[Sequence], Field(min_length=2)]
    """
    Dans l'ordre où elles se jouent ; l'horloge va toujours en avant.
    """
    cout_max_dollars: Annotated[float | None, Field(gt=0.0)] = None
    """
    Le plafond de coût de l'épreuve entière (E11 ; cadrage du moteur, §9.2), lu entre deux séquences : au-delà, l'épreuve s'arrête, et les séquences non jouées comptent zéro heure juste. Absent : la somme des plafonds de ses séquences. Après le pilote : le plus haut coût mesuré sur l'épreuve par un modèle qui la mène au bout, plus la moitié, jamais sous celui d'Opus.
    """
    bilan: Annotated[str | None, Field(pattern="^[a-z0-9_]+$")] = None
    """
    L'identifiant d'une tâche dont les contrôles se lisent sur l'épreuve entière, de l'état du début de la première séquence à celui de la fin de la dernière : la cohérence, le résultat final, les délais. Aucun agent ne la joue ; son énoncé et son budget ne servent pas.
    """
    auteur: Auteur | None = None
    """
    Qui a écrit l'épreuve, qui l'a reprise et qui l'a relue (E21 ; ADR 0015, point 6). Jamais donné à l'agent mesuré, qui ne reçoit que l'énoncé, et jamais dans l'empreinte du jeu : il ne change rien à ce qui est demandé. Absent pour ce qui précède la v2.
    """
