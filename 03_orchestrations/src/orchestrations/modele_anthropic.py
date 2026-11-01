"""Traduction entre la conversation de l'agent, au format compatible OpenAI, et l'API Messages
d'Anthropic, seule à garder le cache de Claude (cadrage du 2026-10-29, §7).

L'agent seul et la reproduction de τ²-bench tiennent leur conversation au format OpenAI. Ce module
la traduit à l'aller (consigne en `system`, appels d'outils en blocs `tool_use`, résultats d'un même
tour en un seul message de blocs `tool_result`, outils en `input_schema`) et traduit la réponse au
retour (texte, appels d'outils, raison de fin, usage), pour que leur boucle ne change pas.

Claude renvoie des blocs de réflexion signés, à rendre tels quels au tour suivant : l'API refuse un
bloc modifié. Le client garde donc le contenu d'origine de chaque réponse (`Tour`) et le renvoie à la
place de sa traduction, tant que le message de l'agent est bien celui de ce tour.

Aucun réglage n'est ajouté en douce : les paramètres de la configuration sont recopiés tels quels,
`cache_control` et `max_tokens` compris ; seul `tool_choice` change de forme.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, cast

VERSION_API = "2023-06-01"
"""En-tête anthropic-version, le seul publié pour l'API Messages."""

CHEMIN = "/v1/messages"

PALIER_DEPASSE = "palier_depasse"
"""Clé ajoutée à l'usage traduit quand la configuration a un palier d'entrée : l'appel l'a-t-il dépassé."""

ECRITS = "cache_creation_input_tokens"
"""Clé de l'usage traduit, reprise d'Anthropic : la part de l'entrée écrite dans le cache."""

CONTEXTE_PLEIN = "model_context_window_exceeded"

FINS = {
    "end_turn": "stop",
    "stop_sequence": "stop",
    "tool_use": "tool_calls",
    "max_tokens": "length",
}
"""Raisons de fin d'Anthropic traduites ; les autres (refusal, pause_turn, contexte plein) restent telles quelles."""

CHOIX_D_OUTIL = {"auto": {"type": "auto"}, "required": {"type": "any"}, "none": {"type": "none"}}

MESSAGE_VIDE = "."
"""Ce qu'on envoie pour un message vide de l'utilisateur : l'API refuse un message sans contenu (« user
messages must have non-empty content », τ²-bench de Haiku, 2026-10-29, quand le client simulé répond
par une chaîne vide), et les API compatibles OpenAI l'acceptaient tel quel."""


@dataclass(frozen=True)
class Tour:
    """Une réponse de Claude : son contenu d'origine, et ce que l'agent en a reçu."""

    contenu: list[dict[str, Any]]
    texte: str | None
    appels: tuple[str, ...]

    def correspond(self, message: Mapping[str, Any]) -> bool:
        """Vrai si le message de l'assistant dans la conversation de l'agent est celui de ce tour."""
        appels = cast(list[dict[str, Any]], message.get("tool_calls") or [])
        return message.get("content") == self.texte and tuple(str(a.get("id", "")) for a in appels) == self.appels


def entetes(cle: str | None) -> dict[str, str]:
    """Les en-têtes de l'API Messages : la clé dans x-api-key, et la version."""
    return {"x-api-key": cle, "anthropic-version": VERSION_API} if cle else {"anthropic-version": VERSION_API}


def _texte(contenu: object) -> str:
    if isinstance(contenu, str):
        return contenu
    if isinstance(contenu, list):
        morceaux = [cast(dict[str, Any], p).get("text") for p in cast(list[object], contenu) if isinstance(p, dict)]
        return "".join(m for m in morceaux if isinstance(m, str))
    return ""


def _blocs_texte(contenu: object) -> list[dict[str, Any]]:
    texte = _texte(contenu)
    return [{"type": "text", "text": texte}] if texte else []


def _blocs_assistant(message: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Un message de l'assistant que le client n'a pas reçu lui-même : reconstruit, sans réflexion."""
    blocs = _blocs_texte(message.get("content"))
    for appel in cast(list[dict[str, Any]], message.get("tool_calls") or []):
        fonction = cast(dict[str, Any], appel.get("function") or {})
        brut: object = fonction.get("arguments") or "{}"
        try:
            arguments: object = json.loads(brut) if isinstance(brut, str) else brut
        except json.JSONDecodeError:
            arguments = {}
        blocs.append(
            {
                "type": "tool_use",
                "id": str(appel.get("id", "")),
                "name": str(fonction.get("name", "")),
                "input": arguments if isinstance(arguments, dict) else {},
            }
        )
    return blocs


def _ajouter_a_l_utilisateur(messages: list[dict[str, Any]], blocs: list[dict[str, Any]]) -> None:
    """Des blocs pour l'utilisateur, joints au message précédent s'il est déjà le sien ; les résultats
    d'outils en tête, comme l'API le demande."""
    if messages and messages[-1]["role"] == "user":
        contenu = cast(list[dict[str, Any]], messages[-1]["content"]) + blocs
    else:
        contenu = blocs
        messages.append({"role": "user", "content": contenu})
    contenu.sort(key=lambda bloc: 0 if bloc.get("type") == "tool_result" else 1)
    messages[-1]["content"] = contenu


def _outil(outil: Mapping[str, Any]) -> dict[str, Any]:
    fonction = cast(Mapping[str, Any], outil.get("function") or outil)
    traduit: dict[str, Any] = {"name": fonction["name"]}
    if fonction.get("description"):
        traduit["description"] = fonction["description"]
    traduit["input_schema"] = fonction.get("parameters") or {"type": "object", "properties": {}}
    return traduit


def _choix_d_outil(valeur: object) -> object:
    """tool_choice au format d'Anthropic : auto, any (required), none, ou un outil nommé."""
    if isinstance(valeur, str):
        return CHOIX_D_OUTIL.get(valeur, valeur)
    if isinstance(valeur, dict):
        choix = cast(dict[str, Any], valeur)
        if choix.get("type") == "function":
            fonction = cast(dict[str, Any], choix.get("function") or {})
            return {"type": "tool", "name": fonction.get("name", "")}
        return choix
    return valeur


def corps(
    modele: str,
    messages: Sequence[Mapping[str, Any]],
    outils: Sequence[Mapping[str, Any]],
    parametres: Mapping[str, Any],
    tours: Sequence[Tour],
) -> dict[str, Any]:
    """Le corps d'une requête à l'API Messages, depuis la conversation de l'agent ; le k-ième message
    de l'assistant reprend le contenu d'origine du k-ième tour gardé, s'il lui correspond."""
    systeme: list[str] = []
    convertis: list[dict[str, Any]] = []
    rang = 0
    for message in messages:
        role = message.get("role")
        if role == "system":
            systeme.append(_texte(message.get("content")))
        elif role == "user":
            blocs = _blocs_texte(message.get("content")) or [{"type": "text", "text": MESSAGE_VIDE}]
            _ajouter_a_l_utilisateur(convertis, blocs)
        elif role == "tool":
            resultat: dict[str, Any] = {"type": "tool_result", "tool_use_id": str(message.get("tool_call_id", ""))}
            texte = _texte(message.get("content"))
            if texte:  # un résultat vide s'envoie sans contenu, l'API refusant un texte vide
                resultat["content"] = texte
            _ajouter_a_l_utilisateur(convertis, [resultat])
        elif role == "assistant":
            tour = tours[rang] if rang < len(tours) else None
            rang += 1
            contenu = tour.contenu if tour is not None and tour.correspond(message) else _blocs_assistant(message)
            convertis.append({"role": "assistant", "content": contenu})
        else:
            raise ValueError(f"rôle de message inconnu : {role!r}")
    requete: dict[str, Any] = {"model": modele, "messages": convertis}
    texte_systeme = "\n\n".join(s for s in systeme if s)
    if texte_systeme:
        requete["system"] = texte_systeme
    if outils:
        requete["tools"] = [_outil(o) for o in outils]
    for cle, valeur in parametres.items():
        requete[cle] = _choix_d_outil(valeur) if cle == "tool_choice" else valeur
    return requete


def _entier(valeur: object) -> int | None:
    return valeur if isinstance(valeur, int) and valeur >= 0 else None


def traduire_usage(usage: object, palier: int | None) -> dict[str, Any]:
    """L'usage d'Anthropic au format de l'agent : l'entrée totale (ni lue ni écrite, lue, écrite),
    la part lue, la part écrite, la sortie ; « ? » pour ce qui manque. Une écriture au cache d'une
    heure, payée à un autre prix, rend la part écrite inconnue."""
    donnees = cast(dict[str, Any], usage) if isinstance(usage, dict) else {}
    reste, lus, ecrits = (
        _entier(donnees.get("input_tokens")),
        _entier(donnees.get("cache_read_input_tokens", 0)),
        _entier(donnees.get(ECRITS, 0)),
    )
    total = None if reste is None or lus is None or ecrits is None else reste + lus + ecrits
    detail = donnees.get("cache_creation")
    heure = _entier(cast(dict[str, Any], detail).get("ephemeral_1h_input_tokens", 0)) if isinstance(detail, dict) else 0
    sortie = _entier(donnees.get("output_tokens"))
    traduit: dict[str, Any] = {
        "prompt_tokens": "?" if total is None else total,
        "completion_tokens": "?" if sortie is None else sortie,
        "prompt_tokens_details": {"cached_tokens": "?" if lus is None else lus},
        ECRITS: "?" if ecrits is None or heure != 0 else ecrits,
    }
    if palier is not None:
        traduit[PALIER_DEPASSE] = total is not None and total > palier
    return traduit


def traduire_reponse(donnees: Mapping[str, Any], palier: int | None) -> tuple[Tour, dict[str, Any]]:
    """Une réponse de l'API Messages : le tour à garder, et la réponse au format de l'agent."""
    blocs = [cast(dict[str, Any], b) for b in cast(list[object], donnees.get("content") or []) if isinstance(b, dict)]
    textes = [str(b.get("text", "")) for b in blocs if b.get("type") == "text"]
    pensees = [str(b.get("thinking", "")) for b in blocs if b.get("type") == "thinking"]
    appels = [
        {
            "id": str(b.get("id", "")),
            "type": "function",
            "function": {
                "name": str(b.get("name", "")),
                "arguments": json.dumps(b.get("input") or {}, ensure_ascii=False),
            },
        }
        for b in blocs
        if b.get("type") == "tool_use"
    ]
    texte = "".join(textes) or None
    message: dict[str, Any] = {"role": "assistant", "content": texte}
    if appels:
        message["tool_calls"] = appels
    pensee = "\n\n".join(p for p in pensees if p.strip())
    if pensee:
        message["reasoning_content"] = pensee
    raison: object = donnees.get("stop_reason")
    fin = FINS.get(raison, raison) if isinstance(raison, str) else None
    rendue: dict[str, Any] = {
        "id": donnees.get("id"),
        "model": donnees.get("model"),
        "choices": [{"index": 0, "message": message, "finish_reason": fin}],
        "usage": traduire_usage(donnees.get("usage"), palier),
    }
    ids = tuple(str(b.get("id", "")) for b in blocs if b.get("type") == "tool_use")
    tour = Tour(contenu=blocs, texte=texte, appels=ids)
    return tour, rendue


def contexte_plein(rendue: Mapping[str, Any]) -> bool:
    """Vrai pour une réponse arrêtée parce que le contexte du modèle est plein."""
    choix = cast(list[dict[str, Any]], rendue.get("choices") or [{}])[0]
    return choix.get("finish_reason") == CONTEXTE_PLEIN
