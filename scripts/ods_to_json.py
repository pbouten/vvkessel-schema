#!/usr/bin/env python3
"""Converteer het VV Kessel schema (ODS) naar JSON voor de publieke GitHub Pages site.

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


def row_cells(row):
    """Geef een lijst van (kolom_index, waarde) voor alle gevulde cellen in een rij."""
    result = []
    col = 0
    for cell in row.findall("table:table-cell", NS):
        repeat = int(cell.get(TABLE_NS + "number-columns-repeated", "1"))
        value = cell_text(cell)
        if value:
            result.append((col, value))
        col += repeat
    return result


def cells_dict(row):
    return dict(row_cells(row))


def parse_match_date(raw, season_start_year):
    """Parse datum zoals '24 January', '29 August' of '26/1/2026' naar ISO-formaat."""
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


def parse_match_table(table, season, team, date_col, home_col, away_col,
                      gather_col, start_col, header_row_idx, first_data_row,
                      result_col=None, players_col=None, with_availability=False):
    """Parse een rijschema-tabel naar een lijst van wedstrijden."""
    rows = table.findall("table:table-row", NS)
    if len(rows) <= header_row_idx:
        return [], []

    header = cells_dict(rows[header_row_idx])
    # Spelerskolommen: alles rechts van de vaste kolommen met een naam in de header
    fixed_cols = {date_col, home_col, away_col, gather_col, start_col}
    if result_col is not None:
        fixed_cols.add(result_col)
    if players_col is not None:
        fixed_cols.add(players_col)
    player_cols = {c: v for c, v in header.items()
                   if c not in fixed_cols and c > start_col and v
                   and not v.isdigit() and v not in ("Leeftijd", "Voetbal gogme")}

    matches = []
    for row in rows[first_data_row:]:
        cells = cells_dict(row)
        raw_date = cells.get(date_col, "")
        if not raw_date:
            continue
        home = cells.get(home_col, "")
        away = cells.get(away_col, "")
        if not home and not away:
            continue  # alleen een datum, geen wedstrijd

        date_iso = parse_match_date(raw_date, season)
        match = {
            "date": date_iso or raw_date,
            "dateLabel": raw_date,
            "home": home,
            "away": away,
            "gatherTime": cells.get(gather_col, ""),
            "startTime": cells.get(start_col, ""),
        }
        if result_col is not None and cells.get(result_col):
            match["result"] = cells[result_col]
        if players_col is not None and cells.get(players_col):
            match["playerCount"] = cells[players_col]

        if with_availability and player_cols:
            avail = {}
            for col, name in player_cols.items():
                status = cells.get(col, "")
                if status:
                    avail[name] = status
            if avail:
                match["availability"] = avail

        matches.append(match)
    return matches, player_cols


def parse_training_table(table, season, with_availability=False):
    """Parse een training-tabel (Training / Train 26-27)."""
    rows = table.findall("table:table-row", NS)
    if not rows:
        return []
    header = cells_dict(rows[0])
    # Kolommen: 0=datum, 1=tijd, 2=week, 3=dag, 4+=begeleiders
    coach_cols = {c: v for c, v in header.items() if c >= 4 and v}

    trainings = []
    for row in rows[1:]:
        cells = cells_dict(row)
        raw_date = cells.get(0, "")
        if not raw_date or "Aantal" in raw_date:
            continue
        date_iso = parse_match_date(raw_date, season)
        entry = {
            "date": date_iso or raw_date,
            "dateLabel": raw_date,
            "time": cells.get(1, ""),
            "day": cells.get(3, ""),
        }
        if with_availability and coach_cols:
            absent = [name for c, name in coach_cols.items() if cells.get(c) == "x"]
            if absent:
                entry["absentCoaches"] = absent
        trainings.append(entry)
    return trainings


def parse_tournament_table(table):
    """Parse de toernooi-tabel."""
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
    return None


def main():
    parser = argparse.ArgumentParser(description="ODS -> JSON converter voor VV Kessel schema")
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

    data = {
        "generatedAt": datetime.now().isoformat(timespec="seconds"),
        "sourceFile": ods_path.name,
        "team": "VV Kessel O9-1JM",
        "seasons": [],
        "trainings": [],
        "tournaments": [],
    }

    # Seizoen 2025-2026: Rijschema_26 (JO8-1JM)
    t = find_table(tables, "Rijschema_26")
    if t is not None:
        matches, players = parse_match_table(
            t, season=2025, team="JO8-1JM",
            date_col=0, home_col=1, away_col=2, gather_col=3, start_col=4,
            header_row_idx=5, first_data_row=6,
            with_availability=args.with_availability)
        data["seasons"].append({
            "label": "2025-2026", "team": "VV Kessel JO8-1JM",
            "players": list(players.values()) if args.with_availability else [],
            "matches": matches,
        })

    # Seizoen 2026-2027: Rijschema_26-27 (O9-1JM)
    t = find_table(tables, "Rijschema_26-27")
    if t is not None:
        matches, players = parse_match_table(
            t, season=2026, team="O9-1JM",
            date_col=1, home_col=2, away_col=3, gather_col=4, start_col=5,
            result_col=6, players_col=7,
            header_row_idx=6, first_data_row=7,
            with_availability=args.with_availability)
        data["seasons"].append({
            "label": "2026-2027", "team": "VV Kessel O9-1JM",
            "players": list(players.values()) if args.with_availability else [],
            "matches": matches,
        })

    # Trainingen
    t = find_table(tables, "Training")
    if t is not None:
        data["trainings"].append({
            "label": "2025-2026",
            "sessions": parse_training_table(t, 2025, args.with_availability),
        })
    t = find_table(tables, "Train 26-27")
    if t is not None:
        data["trainings"].append({
            "label": "2026-2027",
            "sessions": parse_training_table(t, 2026, args.with_availability),
        })

    # Toernooien
    t = find_table(tables, "toernooi ")
    if t is None:
        t = find_table(tables, "toernooi")
    if t is not None:
        data["tournaments"] = parse_tournament_table(t)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    total_matches = sum(len(s["matches"]) for s in data["seasons"])
    print(f"OK: {out_path}")
    print(f"  Seizoenen: {len(data['seasons'])}, wedstrijden: {total_matches}")
    print(f"  Trainingblokken: {len(data['trainings'])}, toernooien: {len(data['tournaments'])}")
    if not args.with_availability:
        print("  Spelerstatussen: NIET meegenomen (gebruik --with-availability om wel te exporteren)")


if __name__ == "__main__":
    main()
