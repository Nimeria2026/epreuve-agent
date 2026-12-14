"""Appel d'un modèle par l'API HTTP compatible OpenAI : vLLM en local, ou un fournisseur ; ou par
l'API Messages d'Anthropic, traduite à l'aller et au retour (modele_anthropic).

Le corps envoyé reste minimal : le nom du modèle, les messages, les outils, et les paramètres de
la configuration, recopiés tels quels. Aucun réglage n'est ajouté en douce : sans paramètre, le
modèle tourne avec les réglages de son éditeur. La réponse est rendue brute, pour que rien ne se
perde entre ce que l'API dit et ce que l'agent en fait ; une seule clé s'y ajoute, TOURS_VIDES,
quand des tours vides ont été rejoués avant elle.

Un tour vide, fini par « stop » sans réponse ni appel d'outil, se rejoue comme une panne
passagère : le fournisseur a perdu ce que le modèle a écrit (gpt-oss-120b chez DeepInfra, JOURNAL,
cent-vingtième entrée). Après les nouveaux essais, l'exécution finit en erreur technique, pas en
échec du modèle. Les jetons des tours rejoués sont facturés : ils restent comptés.
"""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Any, Literal, cast

import anyio
import httpx2
import yaml

from orchestrations import modele_anthropic

type Inconnu = Literal["?"]
type Nombre = int | Inconnu

ATTENTES_SECONDES = (2.0, 10.0)
"""Attentes avant chaque nouvel essai, après un refus passager (429, 5xx) ou une coupure."""

ATTENTE_IMPOSEE_MAX_SECONDES = 120.0
"""Plafond de l'attente demandée par l'en-tête retry-after, que les API compatibles OpenAI envoient
aussi (OpenCode Go annonce des heures, d'où le plafond)."""


class ErreurModele(Exception):
    """L'API du modèle n'a pas donné de réponse exploitable : une panne, pas une faute de l'agent.

    usages_perdus : l'usage des tours vides rejoués en vain, à compter quand même.
    """

    def __init__(self, message: str, usages_perdus: list[object] | None = None) -> None:
        super().__init__(message)
        self.usages_perdus: list[object] = usages_perdus or []


class ContexteDepasse(ErreurModele):
    """Le serveur refuse une conversation plus longue que le contexte du modèle : un échec de
    l'agent, sous un arrêt à part, et non une panne (cadrage du 2026-10-14, choix T3)."""


class DelaiAppelDepasse(ErreurModele):
    """Le modèle n'a pas fini de répondre dans le délai d'un appel : un échec de l'agent, sous un
    arrêt à part, sans nouvel essai (cadrage du second Qwen local, choix S1). Un tour qui s'emballe
    ne finit pas mieux à la deuxième fois, et chaque essai coûterait le délai entier."""


CONTEXTE_DEPASSE = re.compile(
    r"maximum context length|maximum model length|max_model_len|context_length_exceeded"
    r"|context length|too long and exceeds|prompt is too long",
    re.IGNORECASE,
)
"""Ce que disent vLLM, les API compatibles OpenAI et Anthropic quand la conversation dépasse le
contexte."""


def refus_de_contexte(statut: int, texte: str) -> bool:
    """Vrai pour un refus du serveur dû à une conversation trop longue pour le contexte."""
    return statut in (400, 413) and CONTEXTE_DEPASSE.search(texte) is not None


TOURS_VIDES = "tours_vides_rejoues"
"""Clé ajoutée à une réponse : l'usage de chaque tour vide rejoué avant elle."""


def texte_du_contenu(contenu: object) -> str:
    """Le texte écrit d'un contenu de réponse : une chaîne chez les serveurs compatibles OpenAI,
    une liste de blocs typés chez l'API de Mistral pour zai-glm-5-3, où seuls les blocs « text »
    portent la réponse, le raisonnement voyageant dans les blocs « thinking »."""
    if isinstance(contenu, str):
        return contenu
    if not isinstance(contenu, list):
        return ""
    textes: list[str] = []
    for objet in cast(list[object], contenu):
        if not isinstance(objet, dict) or cast(dict[str, Any], objet).get("type") != "text":
            continue
        valeur: object = cast(dict[str, Any], objet).get("text")
        if isinstance(valeur, str):
            textes.append(valeur)
    return "".join(textes)


def _taille_du_champ(valeur: object) -> str:
    """La longueur d'un champ de message pour le diagnostic d'un tour vide, sans son contenu."""
    if isinstance(valeur, str):
        return str(len(valeur))
    if isinstance(valeur, list):
        return str(len(cast(list[object], valeur)))
    return type(valeur).__name__


def tour_vide(donnees: Mapping[str, Any]) -> bool:
    """Vrai pour un tour fini par « stop » sans réponse ni appel d'outil ; un contenu en blocs
    (API de Mistral) compte pour une réponse dès qu'un bloc porte du texte."""
    choix = cast(list[dict[str, Any]], donnees.get("choices") or [{}])[0]
    message = cast(dict[str, Any], choix.get("message") or {})
    return (
        choix.get("finish_reason") == "stop"
        and not message.get("tool_calls")
        and not texte_du_contenu(message.get("content")).strip()
    )


@dataclass(frozen=True)
class ConfigurationModele:
    """Comment joindre un modèle, et comment l'agent le traite (configurations/*.yaml)."""

    role: str
    modele: str
    adresse: str
    cle_env: str | None
    parametres: Mapping[str, Any]
    raisonnement_renvoye: str | None
    """Champ du message de l'assistant où renvoyer son raisonnement au tour suivant ; None sinon."""
    delai_appel_secondes: float
    tours_max: int
    api: Literal["openai", "anthropic"] = "openai"
    """L'API parlée : compatible OpenAI (/chat/completions), ou Messages d'Anthropic (/v1/messages),
    qui seule garde le cache de Claude (cadrage du 2026-10-29, §7)."""
    palier_entree: int | None = None
    """Seuil d'entrée, cache compris, au-delà duquel un appel se paie à un autre prix (Claude Haiku 5.5,
    100 000 jetons) : l'usage de chaque appel dit alors s'il l'a dépassé. None sans palier."""
    entetes: Mapping[str, str] | None = None
    """En-têtes ajoutés à chaque appel. OpenCode Go refuse une requête sans x-opencode-session."""
    graine_par_repetition: bool = False
    """Vrai : chaque appel porte seed = le numéro de la répétition (variable POA_REPETITION, donnée par EASE).
    Sans graine, le serveur d'Inkling-2-Mini rend le même texte à chaque appel : cinq répétitions y valent
    un seul essai (relevé du 2026-11-24)."""


FACULTATIVES = frozenset({"api", "palier_entree", "entetes", "graine_par_repetition"})
"""Clés qu'une configuration peut omettre : celles d'avant le 2026-10-29 restent valides."""


def lire_configuration(chemin: Path) -> ConfigurationModele:
    """Lit une configuration ; refuse une clé manquante ou inconnue, et une API inconnue."""
    donnees = yaml.safe_load(chemin.read_text(encoding="utf-8"))
    if not isinstance(donnees, dict):
        raise ValueError(f"{chemin.name} : un dictionnaire YAML est attendu")
    valeurs = cast(dict[str, Any], donnees)
    toutes = set(ConfigurationModele.__dataclass_fields__)
    obligatoires = toutes - FACULTATIVES
    if not obligatoires <= set(valeurs) <= toutes:
        manquantes, inconnues = sorted(obligatoires - set(valeurs)), sorted(set(valeurs) - toutes)
        raise ValueError(f"{chemin.name} : clés manquantes {manquantes}, clés inconnues {inconnues}")
    if valeurs.get("api", "openai") not in ("openai", "anthropic"):
        raise ValueError(f"{chemin.name} : api inconnue {valeurs['api']!r}, openai ou anthropic attendue")
    if valeurs.get("graine_par_repetition") and valeurs.get("api", "openai") != "openai":
        raise ValueError(f"{chemin.name} : graine_par_repetition ne vaut que pour l'API compatible OpenAI")
    return ConfigurationModele(**valeurs)


def graine_de_la_repetition() -> int:
    """Le numéro de la répétition en cours, que EASE donne au candidat dans POA_REPETITION."""
    valeur = os.environ.get("POA_REPETITION", "")
    if not valeur.isdigit():
        raise ValueError("graine_par_repetition demande POA_REPETITION, que EASE donne à chaque exécution")
    return int(valeur)


def cle_api(nom: str | None, dossier: Path) -> str | None:
    """La clé lue dans la variable d'environnement nom, ou dans le fichier .env du dossier."""
    if nom is None:
        return None
    if os.environ.get(nom):
        return os.environ[nom]
    fichier = dossier / ".env"
    if fichier.is_file():
        for ligne in fichier.read_text(encoding="utf-8").splitlines():
            cle, egal, valeur = ligne.strip().partition("=")
            if egal and cle.strip() == nom:
                return valeur.strip().strip("\"'")
    raise ValueError(f"clé d'API introuvable : ni la variable {nom} ni le fichier .env ne la donnent")


def _nombre(valeur: object) -> Nombre:
    return valeur if isinstance(valeur, int) and valeur >= 0 else "?"


def lire_usage(usage: object) -> tuple[Nombre, Nombre, Nombre]:
    """(entrée, entrée en cache, sortie) d'une réponse ; « ? » pour ce que l'API ne dit pas.

    La part lue en cache se trouve dans prompt_tokens_details.cached_tokens (format OpenAI) ou
    dans prompt_cache_hit_tokens (DeepSeek) ; vLLM 0.27.1 ne la donne pas.
    """
    if not isinstance(usage, dict):
        return "?", "?", "?"
    donnees = cast(dict[str, Any], usage)
    details = donnees.get("prompt_tokens_details")
    cache: object = cast(dict[str, Any], details).get("cached_tokens") if isinstance(details, dict) else None
    if cache is None:
        cache = donnees.get("prompt_cache_hit_tokens")
    return _nombre(donnees.get("prompt_tokens")), _nombre(cache), _nombre(donnees.get("completion_tokens"))


def lire_ecritures(usage: object) -> Nombre | None:
    """La part de l'entrée écrite dans le cache, payée à son propre prix (Anthropic,
    cache_creation_input_tokens) ; None quand l'API n'en dit rien, comme les API compatibles OpenAI."""
    if not isinstance(usage, dict) or "cache_creation_input_tokens" not in usage:
        return None
    return _nombre(cast(dict[str, Any], usage)["cache_creation_input_tokens"])


def palier_depasse(usage: object) -> bool | None:
    """Vrai si l'appel a dépassé le palier d'entrée de sa configuration ; None sans palier."""
    if not isinstance(usage, dict):
        return None
    valeur: object = cast(dict[str, Any], usage).get(modele_anthropic.PALIER_DEPASSE)
    return valeur if isinstance(valeur, bool) else None


def raisonnement_en_champ(message: Mapping[str, Any]) -> str | None:
    """Le raisonnement qu'un message porte dans un champ à part (reasoning_content, reasoning), le seul
    qu'une configuration peut renvoyer dans ce champ au tour suivant. Les blocs thinking d'un contenu en
    liste n'y sont pas : le contenu, recopié tel quel, les porte déjà, et l'API de Mistral refuse le champ
    (HTTP 422, relevé le 2026-12-14 sur Mistral Large 4)."""
    for champ in ("reasoning_content", "reasoning"):
        valeur = message.get(champ)
        if isinstance(valeur, str) and valeur:
            return valeur
    return None


def raisonnement(message: Mapping[str, Any]) -> str | None:
    """Le raisonnement d'un message : reasoning_content chez DeepSeek, reasoning chez vLLM, les
    blocs thinking d'un contenu en liste chez l'API de Mistral."""
    for champ in ("reasoning_content", "reasoning"):
        valeur = message.get(champ)
        if isinstance(valeur, str) and valeur:
            return valeur
    contenu: object = message.get("content")
    if isinstance(contenu, list):
        pensees: list[str] = []
        for objet in cast(list[object], contenu):
            if not isinstance(objet, dict) or cast(dict[str, Any], objet).get("type") != "thinking":
                continue
            for morceau in cast(list[object], cast(dict[str, Any], objet).get("thinking") or []):
                if not isinstance(morceau, dict):
                    continue
                texte: object = cast(dict[str, Any], morceau).get("text")
                if isinstance(texte, str) and texte:
                    pensees.append(texte)
        if pensees:
            return "\n".join(pensees)
    return None


class Modele:
    """Client d'un modèle, à ouvrir par `async with`."""

    def __init__(
        self, configuration: ConfigurationModele, cle: str | None, transport: httpx2.AsyncBaseTransport | None = None
    ) -> None:
        self._configuration = configuration
        self._tours: list[modele_anthropic.Tour] = []
        """Anthropic : le contenu d'origine de chaque réponse, à renvoyer tel quel."""
        if configuration.api == "anthropic":
            entetes = modele_anthropic.entetes(cle)
        else:
            entetes = {"Authorization": f"Bearer {cle}"} if cle else {}
        if configuration.entetes:
            entetes = {**entetes, **configuration.entetes}
        self._client = httpx2.AsyncClient(
            base_url=configuration.adresse.rstrip("/"),
            headers=entetes,
            timeout=configuration.delai_appel_secondes,
            transport=transport,
        )

    async def __aenter__(self) -> Modele:
        return self

    async def __aexit__(
        self, type_: type[BaseException] | None, erreur: BaseException | None, trace: TracebackType | None
    ) -> None:
        await self._client.aclose()

    async def repondre(self, messages: list[dict[str, Any]], outils: list[dict[str, Any]]) -> dict[str, Any]:
        """Un appel au modèle ; quelques nouveaux essais après un refus passager, une coupure ou un tour vide."""
        anthropic = self._configuration.api == "anthropic"
        if anthropic:
            corps = modele_anthropic.corps(
                self._configuration.modele, messages, outils, self._configuration.parametres, self._tours
            )
            chemin = modele_anthropic.CHEMIN
        else:
            corps = {"model": self._configuration.modele, "messages": messages}
            if outils:
                corps["tools"] = outils
            corps |= dict(self._configuration.parametres)
            if self._configuration.graine_par_repetition:
                corps |= cast(dict[str, Any], {"seed": graine_de_la_repetition()})
            chemin = "/chat/completions"
        derniere = ""
        vides: list[object] = []
        tour: modele_anthropic.Tour | None = None
        imposee = 0.0
        for attente in (0.0, *ATTENTES_SECONDES):
            await anyio.sleep(max(attente, imposee) if attente else 0.0)
            imposee = 0.0
            try:
                reponse = await self._client.post(chemin, json=corps)
            except httpx2.ReadTimeout as lenteur:
                raise DelaiAppelDepasse(
                    f"pas de réponse en {self._configuration.delai_appel_secondes:.0f} s ({type(lenteur).__name__})",
                    vides,
                ) from lenteur
            except httpx2.TransportError as coupure:
                derniere = f"{type(coupure).__name__} : {coupure}"
                continue
            if reponse.status_code == 429 or reponse.status_code >= 500:
                derniere = f"HTTP {reponse.status_code} : {reponse.text[:300]}"
                imposee = attente_imposee(reponse.headers.get("retry-after"))
                continue
            if reponse.status_code != 200:
                if refus_de_contexte(reponse.status_code, reponse.text):
                    raise ContexteDepasse(f"HTTP {reponse.status_code} : {reponse.text[:300]}", vides)
                raise ErreurModele(f"HTTP {reponse.status_code} : {reponse.text[:300]}", vides)
            donnees: object = reponse.json()
            if anthropic:
                if not isinstance(donnees, dict) or not isinstance(cast(dict[str, Any], donnees).get("content"), list):
                    raise ErreurModele(f"réponse sans contenu : {reponse.text[:300]}", vides)
                tour, donnees = modele_anthropic.traduire_reponse(
                    cast(dict[str, Any], donnees), self._configuration.palier_entree
                )
                if modele_anthropic.contexte_plein(donnees):
                    raise ContexteDepasse(
                        "fin model_context_window_exceeded : le contexte du modèle est plein",
                        [*vides, donnees.get("usage")],
                    )
            if not isinstance(donnees, dict) or not cast(dict[str, Any], donnees).get("choices"):
                raise ErreurModele(f"réponse sans choix : {reponse.text[:300]}", vides)
            rendue = cast(dict[str, Any], donnees)
            if tour_vide(rendue):
                vides.append(rendue.get("usage"))
                derniere = "tour vide : fin stop, ni réponse ni appel d'outil"
                # Diagnostic : la réponse brute du tour vide, sans son texte ni son raisonnement.
                choix_vide = cast(list[dict[str, Any]], rendue.get("choices") or [{}])[0]
                message_vide = cast(dict[str, Any], choix_vide.get("message") or {})
                champs = ", ".join(f"{k}: {_taille_du_champ(v)}" for k, v in message_vide.items() if k != "role")
                print(
                    f"tour vide brut : finish_reason={choix_vide.get('finish_reason')!r}, "
                    f"usage={rendue.get('usage')}, champs={{{champs}}}",
                    file=sys.stderr,
                    flush=True,
                )
                continue
            if vides:
                rendue[TOURS_VIDES] = vides
            if tour is not None:
                self._tours.append(tour)
            return rendue
        raise ErreurModele(
            f"pas de réponse après {len(ATTENTES_SECONDES) + 1} essais ; dernier échec : {derniere}", vides
        )


def attente_imposee(entete: str | None) -> float:
    """L'attente demandée par l'en-tête retry-after, en secondes, plafonnée ; 0 sans en-tête lisible."""
    if entete is None:
        return 0.0
    try:
        secondes = float(entete)
    except ValueError:
        return 0.0
    return min(max(secondes, 0.0), ATTENTE_IMPOSEE_MAX_SECONDES)
