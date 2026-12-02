"""Vérifie que les liens du catalogue mènent encore à leur annonce.

Chaque fiche promet « voir l'annonce d'origine ». Quand le bien est vendu,
beaucoup de sites suppriment ou redirigent la page — et la règle de sortie ne
peut pas s'en apercevoir sur les gros départements, tronqués à chaque passage
(voir app/liens.py). Ce passage-ci regarde le lien lui-même.

Rotation : les suspects d'abord (un constat de mort attend sa confirmation),
puis chaque domaine à proportion de sa taille — départager sur l'URL revenait
à servir les réseaux dans l'ordre alphabétique, et Safti, 39 % du catalogue,
n'a pas eu un seul lien vérifié en un mois (voir app.liens). Au sein d'un
domaine, les plus anciennement reconstatés — par la collecte ou par ce
passage, le plus récent des deux faisant foi. Chaque URL est notée dans
data/liens_verifies.json ; les constats de mort dans data/liens_morts.json —
au deuxième, l'export retire l'annonce.

Usage :
    python scripts/verifier_liens.py                    # un lot, en rotation
    python scripts/verifier_liens.py --cibles r1949496  # vérifier une annonce
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from app import chargement, liens, robot  # noqa: E402

REEL = RACINE / "data" / "annonces_reel.json"
JOURNAL_MORTS = RACINE / "data" / "liens_morts.json"
JOURNAL_VERIFIES = RACINE / "data" / "liens_verifies.json"
# Les tentatives qui n'ont RIEN constaté — réseau coupé, délai dépassé. Elles
# ne peuvent pas aller dans le journal des vérifiées : cette date-là sert aussi
# à décider qu'une annonce absente du sitemap mérite d'être gardée (voir
# liens.sans_les_vues_vivantes), et un lien qu'on n'a pas réussi à ouvrir ne
# vaut aucun crédit. Mais elle doit exister quelque part, sans quoi la rotation
# croit n'avoir jamais regardé et redonne le tour au même lien sans fin.
JOURNAL_TENTATIVES = RACINE / "data" / "liens_tentatives.json"
UA = robot.USER_AGENT           # le robot dit son nom (voir app/robot.py)


def _charger(chemin: Path) -> dict:
    try:
        return json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _ecrire(chemin: Path, donnees: dict) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(donnees, ensure_ascii=False, indent=1,
                                 sort_keys=True) + "\n", encoding="utf-8")


def observer(url: str, timeout: int = 12) -> tuple[int, str, str]:
    """(statut, url finale, texte) — ce que le réseau répond, brut."""
    requete = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept-Language": "fr-FR,fr;q=0.9"})
    try:
        with urllib.request.urlopen(requete, timeout=timeout) as reponse:
            corps = reponse.read(2_000_000)
            return reponse.status, reponse.geturl(), corps.decode("utf-8", "replace")
    except urllib.error.HTTPError as erreur:
        return erreur.code, url, ""
    except Exception:
        # Réseau injoignable ou délai : on ne conclut RIEN. Une panne de
        # notre côté ne doit pas compter comme une mort du leur.
        return 0, url, ""


def candidats_dans_l_ordre(biens: list[dict], verifies: dict, morts: dict,
                           servis: set, tentatives: dict | None = None) -> list[dict]:
    """Les liens à vérifier, ceux que le site montre d'abord.

    Le fichier n'est pas le catalogue : un bien sur neuf y figure sans être
    servi. Mesuré le 2 octobre : 73 des 126 places du palier sont allées à des
    biens que personne ne verra. L'ordre promis — suspects, palier, rotation —
    vaut à l'intérieur de chaque moitié (voir liens.servis_d_abord).
    """
    montres, autres = liens.servis_d_abord(biens, servis)
    return (liens.ordre_de_verification(montres, verifies, morts, tentatives)
            + liens.ordre_de_verification(autres, verifies, morts, tentatives))


def main() -> None:
    parametres = argparse.ArgumentParser(description=__doc__)
    # Trois cents, et non cent cinquante : mesuré le 14 octobre 2026, un lot de
    # 150 liens se vérifiait en quatre minutes sur un budget de quinze — c'est
    # ce plafond qui bornait le passage, pas le temps — pendant que 670 biens
    # servis n'avaient été reconstatés par personne depuis plus de quarante-
    # cinq jours. Le budget de temps reste le garde-fou ; le même défaut est
    # écrit dans .github/workflows/verifier-liens.yml.
    parametres.add_argument("--max", type=int, default=300,
                            help="liens vérifiés par passage")
    parametres.add_argument("--delai", type=float, default=1.0,
                            help="secondes entre deux requêtes")
    parametres.add_argument("--minutes", type=float, default=15,
                            help="budget de temps total")
    parametres.add_argument("--cibles", default="",
                            help="ne vérifier que les URL contenant ce texte")
    args = parametres.parse_args()

    biens = json.loads(REEL.read_text(encoding="utf-8"))
    urls_du_fichier = {b.get("url") for b in biens if b.get("url")}
    morts = liens.nettoyer(_charger(JOURNAL_MORTS), urls_du_fichier)
    verifies = {u: j for u, j in _charger(JOURNAL_VERIFIES).items()
                if u in urls_du_fichier}
    tentatives = {u: j for u, j in _charger(JOURNAL_TENTATIVES).items()
                  if u in urls_du_fichier}

    # Ce que le site montre vraiment : on rejoue ses filtres plutôt que d'en
    # recopier une liste — une copie finirait par diverger.
    servis = {b["id"] for b in chargement.biens_servis(biens) if b.get("id")}
    candidats = candidats_dans_l_ordre(biens, verifies, morts, servis, tentatives)
    if args.cibles:
        candidats = [b for b in candidats if args.cibles in b["url"]]
    lot = candidats[:args.max]
    print(f"{len(lot)} lien(s) à vérifier sur {len(urls_du_fichier)}"
          f" ({len(morts)} suspect(s) au journal ; "
          f"{sum(1 for b in lot if b.get('id') in servis)} du lot sont servis par le site)")

    aujourd_hui = date.today().isoformat()
    fin = time.monotonic() + args.minutes * 60
    vivants = suspects = injoignables = 0
    # Les verdicts sont d'abord tous recueillis, puis notés : une mention de
    # vente ne se juge qu'au regard de tout le passage sur le même site
    # (voir liens.domaines_ou_la_vente_ne_se_lit_plus).
    observes: list[tuple[str, str, str]] = []
    for bien in lot:
        if time.monotonic() > fin:
            print("  budget de temps atteint — la suite au prochain passage.")
            break
        url = bien["url"]
        statut, url_finale, texte = observer(url)
        time.sleep(args.delai)
        if statut == 0:
            # Notre panne, pas la leur : aucun constat de mort. Mais la
            # tentative est notée, sans quoi ce lien repasserait en tête au
            # prochain passage — et à tous les suivants tant que le site
            # reste injoignable, en occupant la place d'un autre.
            injoignables += 1
            tentatives[url] = aujourd_hui
            continue
        etat, motif = liens.verdict(statut, url, url_finale, texte)
        observes.append((url, etat, motif))
        verifies[url] = aujourd_hui
        # Le lien a répondu : la trace de ses échecs passés n'a plus d'objet.
        tentatives.pop(url, None)

    illisibles = liens.domaines_ou_la_vente_ne_se_lit_plus(
        (url, etat) for url, etat, _ in observes)
    for domaine in sorted(illisibles):
        print(f"  ⚠ {domaine} : la vente se lit sur presque toutes ses pages — "
              "le site a changé, pas le marché ; la mention n'est pas retenue.")
    for url, etat, motif in observes:
        if etat == "vendu" and liens._domaine(url) in illisibles:
            etat, motif = "vivant", ""
        liens.noter(morts, url, etat, aujourd_hui, motif)
        if etat == "vivant":
            vivants += 1
        else:
            suspects += 1
            constat = morts[url]
            print(f"  ✘ {etat} ({motif}) — constat {constat['constats']}"
                  f"/{liens.CONSTATS_REQUIS} : {url[-80:]}")

    confirmes = liens.morts_confirmes(morts)
    print(f"\nvivants : {vivants} · constats de mort : {suspects} · "
          f"injoignables (non comptés) : {injoignables}")
    print(f"retraits confirmés en attente d'export : {len(confirmes)}")
    _ecrire(JOURNAL_MORTS, morts)
    _ecrire(JOURNAL_VERIFIES, verifies)
    _ecrire(JOURNAL_TENTATIVES, tentatives)


if __name__ == "__main__":
    main()
