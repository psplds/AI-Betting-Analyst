import csv
import os
from datetime import datetime
import shutil

SOURCE_FILE = "D1.csv"
TARGET_FILE = "match_odds.csv"

TEAM_NAMES = {
    "M'gladbach": "Borussia Mönchengladbach",
    "Leverkusen": "Bayer 04 Leverkusen",
    "Augsburg": "FC Augsburg",
    "Werder Bremen": "SV Werder Bremen",
    "Freiburg": "SC Freiburg",
    "Stuttgart": "VfB Stuttgart",
    "Hoffenheim": "TSG Hoffenheim",
    "Holstein Kiel": "Holstein Kiel",
    "Mainz": "1. FSV Mainz 05",
    "Union Berlin": "1. FC Union Berlin",
    "RB Leipzig": "RB Leipzig",
    "Bochum": "VfL Bochum",
    "Dortmund": "Borussia Dortmund",
    "Ein Frankfurt": "Eintracht Frankfurt",
    "Wolfsburg": "VfL Wolfsburg",
    "Bayern Munich": "FC Bayern München",
    "St Pauli": "FC St. Pauli",
    "Heidenheim": "1. FC Heidenheim 1846"
}

def normalize_team_name(team_name):

    return TEAM_NAMES.get(team_name, team_name)


if not os.path.exists(SOURCE_FILE):
    print("ERROR: D1.csv not found!")
    exit()

if not os.path.exists(TARGET_FILE):
    print("ERROR: match_odds.csv not found!")
    exit()

print("Both CSV files found successfully.")

historical_odds = {}

with open(SOURCE_FILE, "r", encoding="utf-8-sig", newline="") as file:

    reader = csv.DictReader(file, delimiter="\t")
    
    for row in reader:

        date = datetime.strptime(
            row["Date"].strip(),
            "%d/%m/%Y"
        ).strftime("%Y-%m-%d")
        home = normalize_team_name(row["HomeTeam"].strip())
        away = normalize_team_name(row["AwayTeam"].strip())

        over_odds = row["AvgC>2.5"].strip()
        under_odds = row["AvgC<2.5"].strip()

        if not over_odds or not under_odds:
            continue

        historical_odds[(date, home, away)] = {
            "over_odds": over_odds,
            "under_odds": under_odds
        }
        print("Loaded match:", date, home, "-", away)
    print("Historical matches loaded:", len(historical_odds))
    
    first_match = next(iter(historical_odds.items()))
    
    teams = sorted({
        team
        for _, home, away in historical_odds.keys()
        for team in (home, away)
})

    print("\nHISTORICAL TEAM NAMES:")
    for team in teams:
        print(team)


    print("First match:", first_match)
    
    target_teams = set()

with open(TARGET_FILE, "r", encoding="utf-8-sig", newline="") as file:

    reader = csv.DictReader(file, delimiter="\t")

    for row in reader:
        target_teams.add(row["Home Team"].strip())
        target_teams.add(row["Away Team"].strip())

print("\nTARGET TEAM NAMES:")

for team in sorted(target_teams):
    print(team)

    target_matches = set()

with open(TARGET_FILE, "r", encoding="utf-8-sig", newline="") as file:

    reader = csv.DictReader(file, delimiter="\t")

    for row in reader:

        date = row["Date"][:10]
        home = row["Home Team"].strip()
        away = row["Away Team"].strip()

        target_matches.add((date, home, away))

matched = set(historical_odds.keys()) & target_matches

print("\nMATCHING RESULTS")
print("----------------")
print("Historical matches:", len(historical_odds))
print("Target matches:", len(target_matches))
print("Matched matches:", len(matched))


with open("match_odds_import_preview.csv", "w", encoding="utf-8", newline="") as file:

    fieldnames = ["Date", "Home Team", "Away Team", "Over Odds", "Under Odds"]

    writer = csv.DictWriter(file, fieldnames=fieldnames, delimiter="\t")

    writer.writeheader()

    for row in sorted(historical_odds.items()):

        (date, home, away), odds = row

        writer.writerow({
            "Date": date,
            "Home Team": home,
            "Away Team": away,
            "Over Odds": odds["over_odds"],
            "Under Odds": odds["under_odds"]
        })

print("\nPreview file created successfully.")

shutil.copyfile(TARGET_FILE, "match_odds_backup.csv")

print("Backup created successfully.")

shutil.copyfile(
    "match_odds_import_preview.csv",
    TARGET_FILE
)

print("Historical odds imported successfully.")