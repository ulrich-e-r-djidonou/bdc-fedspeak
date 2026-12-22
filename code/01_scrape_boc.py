"""
01_scrape_boc.py

Scrape les communiqués de presse de décision de taux directeur (FAD,
Fixed Announcement Dates) de la Banque du Canada.

URL pattern : https://www.bankofcanada.ca/YYYY/MM/fad-press-release-YYYY-MM-DD/
Source de la liste : sitemap WordPress de bankofcanada.ca (couverture 2009 à présent).

Usage :
    python 01_scrape_boc.py --mode test          # 5 communiqués récents
    python 01_scrape_boc.py --mode full          # tous les communiqués FAD du sitemap

Sortie :
    data/raw/boc_press_releases.csv
"""

from __future__ import annotations

import argparse
import csv
import re
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from tqdm import tqdm

ROOT = Path(__file__).resolve().parent.parent
DATA_RAW = ROOT / "data" / "raw"
DATA_RAW.mkdir(parents=True, exist_ok=True)

SITEMAP_PATTERN = "https://www.bankofcanada.ca/wp-sitemap-posts-post-{n}.xml"
USER_AGENT = (
    "Mozilla/5.0 (academic-research; bdc-fedspeak; "
    "contact: ulrich.djidonou@gmail.com)"
)
HEADERS = {"User-Agent": USER_AGENT}
SLEEP_BETWEEN = 0.6  # secondes, pour rester poli avec le serveur BdC

# Première phrase d'un communiqué : « The Bank of Canada today announced... »,
# « ... today held... », « The Bank of Canada is raising... » (2017).
DEBUT_COMMUNIQUE_RE = re.compile(r"The Bank of Canada (?:today|is \w+ing its target)")
MOTS_MINIMUM = 150

FAD_URL_RE = re.compile(
    r"https://www\.bankofcanada\.ca/\d{4}/\d{2}/fad-press-release-\d{4}-\d{2}-\d{2}/"
)


def fetch_all_fad_urls() -> list[str]:
    """Parcourt les sitemaps de posts de la BdC et extrait les URLs de communiqués FAD."""
    urls: set[str] = set()
    for n in range(1, 20):  # arrêt automatique sur 404
        url = SITEMAP_PATTERN.format(n=n)
        r = requests.get(url, headers=HEADERS, timeout=30)
        if r.status_code == 404:
            break
        r.raise_for_status()
        urls.update(FAD_URL_RE.findall(r.text))
        time.sleep(SLEEP_BETWEEN)
    # tri chronologique via la date dans l'URL
    return sorted(urls, key=lambda u: re.search(r"(\d{4})-(\d{2})-(\d{2})/$", u).group(0))


def extraire_corps(soup: BeautifulSoup) -> str:
    """Texte du communiqué, même quand la page contient plusieurs <article>.

    Prendre le premier <article> perdait onze communiqués de 2013 à 2016,
    dont les deux baisses surprises de 2015 : sur ces pages, le premier
    <article> est l'encart de la conférence de presse. On retient donc le
    plus petit conteneur qui renferme le début reconnaissable du communiqué
    et assez de texte pour ne pas être un simple extrait.
    """
    for tag in soup.find_all(["script", "style", "nav", "aside", "footer"]):
        tag.decompose()
    conteneurs = soup.find_all(["article", "main"]) + soup.select(
        "div.page-content, div.post-content, div.entry-content"
    )
    if soup.body:
        conteneurs.append(soup.body)
    textes = [c.get_text(" ", strip=True) for c in conteneurs]
    complets = [
        t for t in textes
        if DEBUT_COMMUNIQUE_RE.search(t) and len(t.split()) >= MOTS_MINIMUM
    ]
    if complets:
        return min(complets, key=len)
    return max(textes, key=len, default="")


def parse_release(url: str) -> dict:
    """Extrait date, titre, corps et taux du communiqué."""
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")

    title_el = soup.find("h1")
    title = title_el.get_text(strip=True) if title_el else ""

    # La date de l'URL est celle de l'annonce ; une balise <time> peut
    # appartenir à un encart.
    date_iso = re.search(r"fad-press-release-(\d{4}-\d{2}-\d{2})", url).group(1)

    body = extraire_corps(soup)

    # tentative d'extraction du taux directeur dans le texte
    rate = ""
    m_rate = re.search(r"(?:overnight rate|taux du financement)[^.]{0,80}?(\d+(?:[.,]\d+)?)\s*%", body, re.I)
    if m_rate:
        rate = m_rate.group(1).replace(",", ".")

    return {
        "url": url,
        "date": date_iso,
        "title": title,
        "rate_pct": rate,
        "body": body,
        "body_len": len(body),
    }


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["test", "full"], default="test")
    p.add_argument("--limit", type=int, default=5, help="mode test : nombre de communiqués")
    args = p.parse_args()

    print("Récupération de la liste des communiqués FAD via sitemap...")
    all_urls = fetch_all_fad_urls()
    print(f"{len(all_urls)} URLs FAD trouvées (couverture {all_urls[0][-11:-1]} à {all_urls[-1][-11:-1]})")

    if args.mode == "test":
        # 5 communiqués récents
        urls = all_urls[-args.limit:]
        out_name = "boc_press_releases_sample.csv"
    else:
        urls = all_urls
        out_name = "boc_press_releases.csv"

    print(f"{len(urls)} URLs à parser")

    rows = []
    for url in tqdm(urls, desc="parse"):
        try:
            rows.append(parse_release(url))
        except Exception as e:
            print(f"\nerreur {url} : {e}")
        time.sleep(SLEEP_BETWEEN)

    out_path = DATA_RAW / out_name
    # Une page en erreur ou un sitemap tronqué ne doit pas effacer des
    # communiqués déjà recueillis : on garde l'ancien fichier et on échoue.
    if args.mode == "full" and out_path.exists():
        with open(out_path, encoding="utf-8", newline="") as f:
            deja = {ligne["url"] for ligne in csv.DictReader(f)}
        perdus = sorted(deja - {ligne["url"] for ligne in rows})
        if perdus:
            raise SystemExit(f"{len(perdus)} communiqués connus manquent à l'appel, "
                             f"fichier inchangé. Premier : {perdus[0]}")
    fields = ["url", "date", "title", "rate_pct", "body_len", "body"]
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nÉcrit {len(rows)} lignes dans {out_path}")
    if rows:
        print("\nAperçu :")
        for r in rows[:5]:
            print(f"  {r['date']} | {r['title'][:70]} | taux={r['rate_pct']}% | {r['body_len']} car.")


if __name__ == "__main__":
    main()
