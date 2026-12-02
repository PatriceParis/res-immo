"""Une mention « vendu » sur TOUTES les pages d'un site n'est pas le marché.

Le 30 novembre 2026, d'un passage à l'autre, plus aucune page Safti n'a été
jugée vivante par le vérificateur de liens :

    passage du 29/11 : 132 pages Safti vérifiées — 70 vivantes, 10 « vendues »
    passage du 30/11 : 131 pages Safti vérifiées —  0 vivante, 116 « vendues »
    passage du 02/12 : 201 pages Safti vérifiées —  0 vivante, 165 « vendues »

Au deuxième constat, 127 annonces Safti sont sorties du catalogue. Ouvertes
le 2 décembre, elles étaient en ligne, à vendre, sans compromis ; l'une
affichait même une baisse de prix récente. Le code de la page Safti avait
changé, et la mention lue dans le HTML brut n'était plus une nouvelle du
marché. Pendant ce temps, IAD restait dans ses proportions habituelles
(32 vivantes pour 58 « vendues ») : ce n'était pas le vérificateur qui
déraillait, c'était un site.

Ces tests tiennent les deux sens : sur un site où la vente se lit partout,
la mention ne fait plus mourir personne ; sur un site où elle se lit
normalement, elle continue de retirer les biens vendus.
"""

import importlib.util
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from app import liens  # noqa: E402

PAGE_A_VENDRE = "<html><title>Maison à vendre</title><body>Maison 5 pièces</body></html>"
PAGE_VENDUE = "<html><title>Maison</title><body>Sous compromis</body></html>"


def _safti(n: int) -> str:
    return f"https://www.safti.fr/annonces/achat/maison/x-57890/{1_600_000 + n}"


def _iad(n: int) -> str:
    return f"https://www.iadfrance.fr/annonce/maison-vente-4-pieces-x-90m2/r{2_000_000 + n}"


# --- la règle -----------------------------------------------------------------

def test_un_site_dont_toutes_les_pages_se_disent_vendues_est_repere():
    verdicts = [(_safti(n), "vendu") for n in range(165)] + [
        (_safti(1000 + n), "mort") for n in range(36)]
    assert liens.domaines_ou_la_vente_ne_se_lit_plus(verdicts) == {"safti.fr"}


def test_un_reseau_qui_vend_beaucoup_mais_pas_tout_n_est_pas_repere():
    """Les proportions d'IAD au passage du 2 décembre : 58 « vendues », 32
    vivantes. Le tri par suspects d'abord fait lire beaucoup de ventes —
    c'est normal, et elles sont réelles (« Sous compromis » affiché)."""
    verdicts = ([(_iad(n), "vendu") for n in range(58)]
                + [(_iad(100 + n), "vivant") for n in range(32)])
    assert liens.domaines_ou_la_vente_ne_se_lit_plus(verdicts) == set()


def test_trop_peu_de_pages_ne_suffisent_pas_a_juger_un_site():
    """Une petite agence dont les trois biens vérifiés sont vendus le sont
    peut-être vraiment : on ne conclut rien sur un échantillon minuscule."""
    verdicts = [(f"https://petite-agence.fr/bien/{n}", "vendu") for n in range(3)]
    assert liens.domaines_ou_la_vente_ne_se_lit_plus(verdicts) == set()


def test_les_pages_mortes_ne_comptent_pas_dans_la_proportion():
    """Une redirection ou un 404 ne dit rien de la lecture du texte : seules
    les pages servies à leur adresse entrent dans le calcul."""
    verdicts = ([(_iad(n), "vendu") for n in range(30)]
                + [(_iad(100 + n), "vivant") for n in range(30)]
                + [(_iad(200 + n), "mort") for n in range(500)])
    assert liens.domaines_ou_la_vente_ne_se_lit_plus(verdicts) == set()


# --- le script ----------------------------------------------------------------

def _charger_script():
    spec = importlib.util.spec_from_file_location(
        "verifier_liens_vente", RACINE / "scripts" / "verifier_liens.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _passage(tmp_path, monkeypatch, urls, pages, journal=None):
    module = _charger_script()
    reel = tmp_path / "annonces_reel.json"
    reel.write_text(json.dumps([{"id": f"b{i}", "url": u} for i, u in enumerate(urls)]))
    morts = tmp_path / "liens_morts.json"
    morts.write_text(json.dumps(journal or {}))
    monkeypatch.setattr(module, "REEL", reel)
    monkeypatch.setattr(module, "JOURNAL_MORTS", morts)
    monkeypatch.setattr(module, "JOURNAL_VERIFIES", tmp_path / "verifies.json")
    monkeypatch.setattr(module, "JOURNAL_TENTATIVES", tmp_path / "tentatives.json")
    monkeypatch.setattr(module.chargement, "biens_servis", lambda biens: biens)
    monkeypatch.setattr(module.time, "sleep", lambda *_: None)
    monkeypatch.setattr(module, "observer", lambda url, timeout=12: (200, url, pages[url]))
    monkeypatch.setattr(sys, "argv", ["verifier_liens.py", "--max", "1000"])
    module.main()
    return json.loads(morts.read_text()), json.loads((tmp_path / "verifies.json").read_text())


def test_sur_un_site_qui_se_dit_vendu_partout_personne_ne_meurt(tmp_path, monkeypatch, capsys):
    """Le cas Safti : toutes les pages lisent « vendu ». Aucun constat de mort,
    et les constats déjà posés à tort par le passage précédent sont levés —
    la page a répondu à sa propre adresse, c'est qu'elle vit."""
    urls = [_safti(n) for n in range(40)]
    deja = {urls[0]: {"constats": 1, "dernier": "2026-11-30",
                      "motif": "la page annonce la vente"}}
    journal, verifies = _passage(tmp_path, monkeypatch, urls,
                                 {u: PAGE_VENDUE for u in urls}, deja)
    assert journal == {}
    assert set(verifies) == set(urls)
    assert "safti.fr" in capsys.readouterr().out


def test_sur_un_site_ordinaire_la_vente_retire_toujours(tmp_path, monkeypatch):
    """La garde ne doit pas éteindre la règle : chez IAD, où la moitié des
    pages vivent, une page « Sous compromis » reçoit bien son constat."""
    vendues = [_iad(n) for n in range(25)]
    vivantes = [_iad(100 + n) for n in range(25)]
    pages = {**{u: PAGE_VENDUE for u in vendues}, **{u: PAGE_A_VENDRE for u in vivantes}}
    journal, _ = _passage(tmp_path, monkeypatch, vendues + vivantes, pages)
    assert set(journal) == set(vendues)
    assert all(c["motif"] == "la page annonce la vente" for c in journal.values())
