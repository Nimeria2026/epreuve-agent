// Généré depuis 01_contrats/resultat_epreuve.schema.json par make contrats.
// Ne pas modifier à la main : modifier le schéma, puis régénérer.

/**
 * Un passage du candidat sur une épreuve de synthèse, pour une répétition (cadrage du moteur des séquences du 2026-10-31). Chaque séquence jouée a son résultat de tâche, au contrat resultat_execution, dans resultats/<tâche>_r<répétition>.json du run ; celui-ci dit leur enchaînement, l'arrivée posée avant chacune, et le bilan, lu sur l'épreuve entière.
 */
export interface ResultatEpreuve {
  /**
   * Le run, nommé comme son dossier.
   */
  run: string;
  epreuve: ReferenceEpreuve;
  repetition: number;
  /**
   * Les séquences jouées, dans l'ordre ; moins que celles de l'épreuve si une erreur technique l'a interrompue, ou si son plafond de coût l'a arrêtée.
   *
   * @minItems 1
   */
  sequences: [SequenceEnchainee, ...SequenceEnchainee[]];
  /**
   * Les contrôles du bilan, lus sur l'état du début de l'épreuve et celui de la fin de la dernière séquence ; null sans bilan, ou si l'épreuve s'est interrompue.
   */
  bilan: [ControleBilan, ...ControleBilan[]] | null;
  /**
   * Une panne, et non un échec de l'agent, a interrompu l'épreuve : elle se reprend entière et ne compte pas.
   */
  erreur_technique: boolean;
  /**
   * Le coût cumulé a passé le plafond de l'épreuve entre deux séquences : elle s'est arrêtée là, les séquences non jouées comptent zéro heure juste (cadrage du moteur, §9.2).
   */
  plafond_atteint: boolean;
  /**
   * Les essais tombés en panne avant celui-ci, gardés dans pannes/ du run (cadrage du moteur, §9.1) ; 0 pour un essai venu du premier coup.
   */
  reprises: number;
  /**
   * Chaque séquence réussie et, s'il y en a un, chaque contrôle du bilan à son score plein.
   */
  reussie: boolean;
}
export interface ReferenceEpreuve {
  identifiant: string;
  version: number;
}
export interface SequenceEnchainee {
  tache: string;
  version: number;
  /**
   * Les cas d'arrivée retenus avant la séquence, comptés à partir de 1 dans la liste des arrivées de la séquence, un par groupe où un cas était vrai, dans l'ordre des groupes ; vide pour la première séquence.
   */
  cas: number[];
  /**
   * Les compléments posés avant la séquence, dans l'ordre où ils se sont posés ; vide si rien ne s'est posé.
   */
  arrivees: string[];
}
/**
 * Le score d'un contrôle du bilan, comme celui d'un contrôle de tâche (resultat_execution, ResultatControle).
 */
export interface ControleBilan {
  numero: number;
  famille: "resultat" | "absence_effet_de_bord" | "respect_des_regles" | "budget" | "contenu" | "provenance";
  poids: number;
  score: number;
  detail: string | null;
}
