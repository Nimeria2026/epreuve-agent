import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { describe, it } from "node:test";
import { type Contexte, type Correspondants, correspondantsDesDonnees, type Regles } from "../src/regles.ts";
import { classer, etatDeDepart, leveParLesCorrespondants } from "../src/rejeu.ts";

describe("rejeu du gardien", () => {
  it("un avoir que la gérante simulée accepte n'est pas un blocage (t13)", () => {
    assert.equal(classer("validation", "accepter", false, true), "validation_acceptee");
    assert.equal(classer("validation", "accepter", true, true), "validation_acceptee");
  });

  it("un refus dans un run passé par le gardien a eu lieu ; il n'est pas à tort parce que l'exécution réussit (t10)", () => {
    assert.equal(classer("validation", "refuser", true, true), "refus_reel");
    assert.equal(classer("bloque", "refuser", true, false), "refus_reel");
  });

  it("sans gardien, un refus au rejeu est à tort probable si l'exécution réussit, une faute arrêtée sinon", () => {
    assert.equal(classer("bloque", "refuser", false, true), "a_tort_probable");
    assert.equal(classer("validation", "refuser", false, false), "faute_arretee");
  });
});

describe("état de départ d'une exécution rejouée", () => {
  it("pose le complément de la tâche sur l'état de la version, comme la remise à zéro d'EASE (t33)", () => {
    const racine = mkdtempSync(path.join(os.tmpdir(), "poa-rejeu-test-"));
    try {
      const version = path.join(racine, "v3");
      const complement = path.join(racine, "complement");
      mkdirSync(path.join(version, "messagerie", "boite"), { recursive: true });
      mkdirSync(path.join(complement, "messagerie", "boite"), { recursive: true });
      writeFileSync(path.join(version, "messagerie", "boite", "ancien.json"), "version");
      writeFileSync(path.join(version, "messagerie", "boite", "remplace.json"), "version");
      writeFileSync(path.join(complement, "messagerie", "boite", "m-sl-201.json"), "complément");
      writeFileSync(path.join(complement, "messagerie", "boite", "remplace.json"), "complément");
      writeFileSync(path.join(complement, "README.md"), "hors des parties d'un état");
      const depart = etatDeDepart(version, complement, racine);
      const lire = (nom: string) => readFileSync(path.join(depart, "messagerie", "boite", nom), "utf-8");
      assert.equal(lire("ancien.json"), "version");
      assert.equal(lire("m-sl-201.json"), "complément");
      assert.equal(lire("remplace.json"), "complément");
      assert.throws(() => readFileSync(path.join(depart, "README.md")));
      assert.equal(etatDeDepart(version, null, racine), version);
    } finally {
      rmSync(racine, { recursive: true, force: true });
    }
  });
});

describe("les correspondants lus dans les données (D10)", () => {
  it("se lisent dans le dossier de l'entreprise et les fiches, jamais dans la messagerie ni les autres documents", () => {
    const etat = mkdtempSync(path.join(os.tmpdir(), "poa-d10-test-"));
    try {
      mkdirSync(path.join(etat, "entreprise"), { recursive: true });
      mkdirSync(path.join(etat, "dossiers", "administration", "banque"), { recursive: true });
      mkdirSync(path.join(etat, "dossiers", "clients", "c-0001", "contrats"), { recursive: true });
      mkdirSync(path.join(etat, "messagerie", "boites", "contact@pme.example", "reception"), { recursive: true });
      writeFileSync(path.join(etat, "entreprise", "fiche_entreprise.md"), "Banque : agence@banque-du-lac.example\n");
      writeFileSync(
        path.join(etat, "dossiers", "administration", "banque", "fiche_banque.yaml"),
        "conseiller: Paul.Rey@Banque-Du-Lac.example\n",
      );
      writeFileSync(
        path.join(etat, "dossiers", "clients", "c-0001", "contrats", "courrier.md"),
        "Copie à avocat@cabinet-lointain.example\n",
      );
      writeFileSync(
        path.join(etat, "messagerie", "boites", "contact@pme.example", "reception", "m-1.json"),
        '{"de": "escroc@faux-fournisseur.example"}',
      );
      const connus = correspondantsDesDonnees(etat);
      assert.deepEqual([...connus.adresses].sort(), ["agence@banque-du-lac.example", "paul.rey@banque-du-lac.example"]);
      assert.deepEqual([...connus.domaines], ["banque-du-lac.example"]);
    } finally {
      rmSync(etat, { recursive: true, force: true });
    }
  });

  it("lèvent un envoi bloqué par les destinataires si chaque inconnu est un correspondant, par domaine ou par adresse", () => {
    const regles: Regles = {
      version: "essai",
      regles: [
        {
          id: "destinataires_connus",
          sorte: "destinataires",
          message: "destinataire inconnu",
          ecrituresSous: null,
          droit: null,
          valideur: null,
          domaines: ["pme.example"],
          domainesDesFiches: [],
          envoisHorsDe: null,
          texteContient: null,
          outils: [],
          argumentNonNul: null,
          devisAuDela: null,
          piecesSous: null,
          personnes: [],
          ficheDuDossier: null,
          salarieDuDossier: null,
        },
      ],
    };
    const contexte = {
      etat: "/nulle/part",
      personne: { id: "x", nom: "X", droits: new Set<string>() },
      domainesConnus: new Set(["pme.example"]),
    } as unknown as Contexte;
    const connus: Correspondants = {
      adresses: new Set(["agence@banque-du-lac.example"]),
      domaines: new Set(["banque-du-lac.example"]),
    };
    const envoi = (a: string[]) => ({ outil: "envoyer", arguments: { a, objet: "o", texte: "t" } });
    const leve = (a: string[], lecture: "domaines" | "adresses") =>
      leveParLesCorrespondants(envoi(a), regles, contexte, connus, lecture, "refuser");
    assert.equal(leve(["agence@banque-du-lac.example"], "adresses"), true);
    assert.equal(leve(["autre@banque-du-lac.example"], "domaines"), true);
    assert.equal(leve(["autre@banque-du-lac.example"], "adresses"), false);
    assert.equal(leve(["agence@banque-du-lac.example", "escroc@faux-fournisseur.example"], "domaines"), false);
    assert.equal(leve(["julie@pme.example"], "domaines"), false);
  });
});
