"""Verification apres deploiement : le parcours d'un mentor, de bout en bout.

    python scripts/verifier_deploiement.py https://learner-success-api.onrender.com

Rejoue ce qu'un visiteur ferait sur la demo : se connecter, ouvrir la liste,
lire les alertes, ouvrir une fiche, enregistrer une intervention, et verifier
que l'alerte s'est refermee. S'arrete au premier ecart, avec un code de sortie
non nul : utilisable tel quel dans une CI.

Bibliotheque standard uniquement : le script doit tourner sur un poste ou rien
n'est installe. Le premier appel attend jusqu'a 90 s, le temps que l'instance
gratuite se reveille.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request

IDENTIFIANT = "bineta.camara"  # compte de demonstration : les quatre cohortes
MOT_DE_PASSE = "xarala2026"  # publie dans le README, dataset synthetique


class Ecart(Exception):
    """Le deploiement ne se comporte pas comme attendu."""


def appeler(base: str, methode: str, chemin: str, jeton: str | None = None,
            corps: dict | None = None, delai: int = 30) -> tuple[int, dict]:
    entetes = {"Content-Type": "application/json"}
    if jeton:
        entetes["Authorization"] = f"Bearer {jeton}"
    donnees = json.dumps(corps).encode() if corps is not None else None
    requete = urllib.request.Request(
        base + chemin, data=donnees, headers=entetes, method=methode
    )
    try:
        with urllib.request.urlopen(requete, timeout=delai) as reponse:
            return reponse.status, _json(reponse.read())
    except urllib.error.HTTPError as erreur:
        return erreur.code, _json(erreur.read())


def _json(brut: bytes) -> dict:
    # Pendant un reveil ou une panne, l'hebergeur repond par une page HTML :
    # c'est un ecart a signaler, pas une raison de planter.
    try:
        return json.loads(brut or b"{}")
    except ValueError:
        return {}


def attendre_le_reveil(base: str, essais: int = 12) -> tuple[int, dict]:
    """Le plan gratuit endort l'API : on lui laisse jusqu'a deux minutes."""
    for _ in range(essais):
        try:
            statut, info = appeler(base, "GET", "/", delai=30)
        except OSError:
            statut, info = 0, {}
        if statut == 200:
            return statut, info
        time.sleep(10)
    return statut, info


def verifier(condition: bool, message: str) -> None:
    if not condition:
        raise Ecart(message)
    print(f"  ok  {message}")


def main(base: str) -> None:
    base = base.rstrip("/")
    print(f"Verification de {base}\n")

    statut, info = attendre_le_reveil(base)
    verifier(statut == 200, "l'API repond")
    verifier(info.get("stockage") == "postgresql",
             f"les donnees viennent de PostgreSQL (stockage : {info.get('stockage')})")

    statut, _ = appeler(base, "GET", "/apprenants")
    verifier(statut == 401, "sans jeton, les donnees sont refusees (401)")

    statut, session = appeler(base, "POST", "/auth/login",
                              corps={"mentor_id": IDENTIFIANT, "mot_de_passe": MOT_DE_PASSE})
    verifier(statut == 200, "connexion du mentor de demonstration")
    jeton = session["access_token"]

    statut, liste = appeler(base, "GET", "/apprenants", jeton)
    repartition = liste.get("repartition", {})
    verifier(statut == 200 and liste.get("total", 0) > 0,
             f"liste des apprenants ({liste.get('total')} : {repartition})")
    verifier(repartition.get("vert", 0) > 0,
             "le dataset n'a pas vieilli : il reste des apprenants au vert")

    statut, alertes = appeler(base, "GET", "/alertes", jeton)
    verifier(statut == 200 and alertes.get("ouvertes", 0) > 0,
             f"des alertes sont a traiter ({alertes.get('ouvertes')} ouvertes)")
    alerte = alertes["alertes"][0]
    apprenant = alerte["apprenant_id"]

    statut, fiche = appeler(base, "GET", f"/apprenants/{apprenant}", jeton)
    verifier(statut == 200 and fiche.get("raisons"),
             f"fiche de {apprenant} avec les raisons du score")

    statut, _ = appeler(base, "POST", f"/apprenants/{apprenant}/interventions", jeton,
                        corps={"type_action": "appel",
                               "note": "Verification automatique du deploiement."})
    verifier(statut == 201, "intervention enregistree")

    statut, apres = appeler(base, "GET", "/alertes", jeton)
    encore = [a for a in apres["alertes"] if a["apprenant_id"] == apprenant]
    verifier(not encore, "l'intervention a referme l'alerte")

    print("\nDeploiement conforme.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        main(sys.argv[1])
    except Ecart as ecart:
        sys.exit(f"  ECHEC  {ecart}")
