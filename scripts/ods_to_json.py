#!/usr/bin/env python3
"""Converteer het VV Kessel O9-1JM schema (ODS) naar JSON voor de publieke GitHub Pages site.

Verwachte structuur van het ODS-bestand (na herstructurering):
  - Blad "Wedstrijden 2026-2027": rijschema met op rij 6 de koppen
    (C1=datum, C2=thuis, C3=uit, C4=verzameltijd, C5=aanvang, C6=uitslag,
    C7=aantal spelers, C8+=spelers) en wedstrijden vanaf rij 7.
  - Blad "Trainingen 2026-2027": C0=datum, C1=weeknummer, C2=dag, C3+=begeleiders.
  - Blad "Toernooien": C0=dag, C1=datum, C2=vereniging, C3=plaats,
    C4=bijzonderheden, C5=inschrijfdatum, C6+=teams/begeleiders.

Gebruik:
    python scripts/ods_to_json.py
    python scripts/ods_to_json.py --ods "VVK JO-8_9 2025-2027 Schema.ods" --out docs/data/schema.json
    python scripts/ods_to_json.py --with-availability   # neem spelerstatussen mee (privacy!)

Standaard worden GEEN individuele spelerstatussen (afwezig/reserve/rijden/wassen)
meegeëxporteerd, omdat dit persoonsgegevens van kinderen zijn. Gebruik
--with-availability alleen als je dit bewust publiek wilt maken.
"""

import argparse
import json
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

NS = {
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
}
TABLE_NS = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"

SHEET_MATCHES = "Wedstrijden 2026-2027"
SHEET_TRAININGS = "Trainingen 2026-2027"
SHEET_TOURNAMENTS = "Toernooien"

MONTHS_NL = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
    "januari": 1, "februari": 2, "maart": 3, "april": 4, "mei": 5, "juni": 6,
    "juli": 7, "augustus": 8, "september": 9, "oktober": 10, "november": 11, "december": 12,
}


def cell_text(cell):
    """Geef de tekst van een cel (alle text:p samengevoegd)."""
    parts = [p.text or "" for p in cell.findall("text:p", NS)]
    return "".join(parts).strip()


def cells_dict(row):
    """Geef een dict {kolom_index: waarde} voor alle gevulde cellen in een rij."""
    result = {}
    col = 0
    for cell in row.findall("table:table-cell", NS):
        repeat = int(cell.get(TABLE_NS + "number-columns-repeated", "1"))
        value = cell_text(cell)
        if value:
            result[col] = value
        col += repeat
    return result


def parse_match_date(raw, season_start_year):
    """Parse datum zoals '24 August', '24/8/2026' of '23-May-26' naar ISO-formaat."""
    raw = raw.strip()
    # Formaat: 26/1/2026 of 19/1
    m = re.match(r"^(\d{1,2})/(\d{1,2})(?:/(\d{4}))?$", raw)
    if m:
        day, month = int(m.group(1)), int(m.group(2))
        year = int(m.group(3)) if m.group(3) else None
        if year is None:
            year = season_start_year if month >= 8 else season_start_year + 1
        return f"{year:04d}-{month:02d}-{day:02d}"
    # Formaat: 24 January / 29 August
    m = re.match(r"^(\d{1,2})\s+([A-Za-z]+)$", raw)
    if m:
        day = int(m.group(1))
        month = MONTHS_NL.get(m.group(2).lower())
        if month:
            year = season_start_year if month >= 8 else season_start_year + 1
            return f"{year:04d}-{month:02d}-{day:02d}"
    # Formaat: 23-May-26
    m = re.match(r"^(\d{1,2})-([A-Za-z]+)-(\d{2,4})$", raw)
    if m:
        day = int(m.group(1))
        month = MONTHS_NL.get(m.group(2).lower())
        year = int(m.group(3))
        if year < 100:
            year += 2000
        if month:
            return f"{year:04d}-{month:02d}-{day:02d}"
    return None


def check_first_names_only(names):
    """Waak ervoor dat er geen volledige namen in de publieke data komen.

    De publieke site mag alleen voornamen tonen. Vermoedens van volledige
    namen (bijv. 'Jesse Allard' of 'Yleizja Huijnen (GK)') blokkeren de export.
    """
    full = [n for n in names if re.match(r"^[A-Z][A-Za-zà-ÿ]+\s+[A-Z(]", n)]
    if full:
        sys.exit("Export geblokkeerd: mogelijke volledige namen gevonden "
                 f"(alleen voornamen zijn toegestaan): {', '.join(sorted(set(full)))}")


def parse_match_table(table, season, with_availability=False):
    """Parse het wedstrijdenblad naar een lijst van wedstrijden."""
    rows = table.findall("table:table-row", NS)
    header = cells_dict(rows[6])
    # Vaste kolommen: 1=datum, 2=thuis, 3=uit, 4=verzamelen, 5=aanvang,
    # 6=uitslag, 7=aantal spelers. Speler kolommen: 8 t/m 18.
    player_cols = {c: v for c, v in header.items()
                   if 8 <= c <= 18 and v and not v.isdigit()}
    if with_availability:
        check_first_names_only(player_cols.values())

    matches = []
    for row in rows[7:]:
        cells = cells_dict(row)
        raw_date = cells.get(1, "")
        home = cells.get(2, "")
        away = cells.get(3, "")
        if not raw_date or (not home and not away):
            continue

        match = {
            "date": parse_match_date(raw_date, season) or raw_date,
            "dateLabel": raw_date,
            "home": home,
            "away": away,
            "gatherTime": cells.get(4, ""),
            "startTime": cells.get(5, ""),
        }
        if cells.get(6):
            match["result"] = cells[6]
        if cells.get(7):
            match["playerCount"] = cells[7]

        if with_availability and player_cols:
            avail = {name: cells[c] for c, name in player_cols.items() if cells.get(c)}
            if avail:
                match["availability"] = avail

        matches.append(match)
    return matches, player_cols


def parse_training_table(table, season, with_availability=False):
    """Parse het trainingsblad: C0=datum, C1=weeknummer, C2=dag, C3+=begeleiders.

    Er zijn twee begeleidersgroepen (bijv. C3-C7 en C9-C13) met dezelfde namen.
    """
    rows = table.findall("table:table-row", NS)
    if not rows:
        return []
    header = cells_dict(rows[0])
    coach_cols = {c: v for c, v in header.items() if c >= 3 and v}
    if with_availability:
        check_first_names_only(coach_cols.values())

    trainings = []
    for row in rows[1:]:
        cells = cells_dict(row)
        raw_date = cells.get(0, "")
        if not raw_date:
            continue  # o.a. de samenvattingsrij "Aantal trainingen"
        entry = {
            "date": parse_match_date(raw_date, season) or raw_date,
            "dateLabel": raw_date,
            "day": cells.get(2, ""),
            "week": cells.get(1, ""),
        }
        if with_availability and coach_cols:
            absent = sorted({name for c, name in coach_cols.items() if cells.get(c) == "x"})
            if absent:
                entry["absentCoaches"] = absent
        trainings.append(entry)
    return trainings


def parse_tournament_table(table):
    """Parse het toernooibladen."""
    rows = table.findall("table:table-row", NS)
    if not rows:
        return []
    tournaments = []
    for row in rows[1:]:
        cells = cells_dict(row)
        if not cells.get(1):
            continue
        entry = {
            "day": cells.get(0, ""),
            "dateLabel": cells.get(1, ""),
            "club": cells.get(2, ""),
            "place": cells.get(3, ""),
            "notes": cells.get(4, ""),
            "signupDate": cells.get(5, ""),
        }
        teams = {c: v for c, v in cells.items() if 6 <= c <= 9 and v}
        if teams:
            entry["teams"] = teams
        tournaments.append(entry)
    return tournaments


def find_table(tables, name):
    for t in tables:
        if t.get(TABLE_NS + "name") == name:
            return t
    available = [t.get(TABLE_NS + "name") for t in tables]
    sys.exit(f"Blad '{name}' niet gevonden in het ODS-bestand. "
             f"Aanwezige bladen: {available}")


def main():
    parser = argparse.ArgumentParser(description="ODS -> JSON converter voor VV Kessel O9-1JM")
    parser.add_argument("--ods", default="VVK JO-8_9 2025-2027 Schema.ods")
    parser.add_argument("--out", default="docs/data/schema.json")
    parser.add_argument("--with-availability", action="store_true",
                        help="Neem individuele spelerstatussen mee (persoonsgegevens!)")
    args = parser.parse_args()

    ods_path = Path(args.ods)
    if not ods_path.exists():
        sys.exit(f"ODS-bestand niet gevonden: {ods_path}")

    with zipfile.ZipFile(ods_path) as z:
        root = ET.fromstring(z.read("content.xml"))
    tables = root.findall(".//table:table", NS)

    season = 2026
    matches, players = parse_match_table(
        find_table(tables, SHEET_MATCHES), season, args.with_availability)

    # Sorteer op datum zodat nieuwe regels onderaan het blad geen probleem zijn.
    # Datums zonder ISO-formaat komen achteraan te staan.
    matches.sort(key=lambda m: (not re.match(r"^\d{4}-\d{2}-\d{2}$", m["date"]), m["date"]))

    data = {
        "generatedAt": datetime.now().isoformat(timespec="seconds"),
        "sourceFile": ods_path.name,
        "team": "VV Kessel O9-1JM",
        "seasons": [{
            "label": "2026-2027",
            "team": "VV Kessel O9-1JM",
            "players": list(players.values()) if args.with_availability else [],
            "matches": matches,
        }],
        "trainings": [{
            "label": "2026-2027",
            "sessions": parse_training_table(
                find_table(tables, SHEET_TRAININGS), season, args.with_availability),
        }],
        "tournaments": parse_tournament_table(find_table(tables, SHEET_TOURNAMENTS)),
    }

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"OK: {out_path}")
    print(f"  Wedstrijden: {len(matches)}")
    print(f"  Trainingen: {len(data['trainings'][0]['sessions'])}")
    print(f"  Toernooien: {len(data['tournaments'])}")
    if not args.with_availability:
        print("  Spelerstatussen: NIET meegenomen (gebruik --with-availability om wel te exporteren)")


if __name__ == "__main__":
    main()
