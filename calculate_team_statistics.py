
import os
import requests
import time

TOKEN = os.getenv("AIRTABLE_TOKEN")
BASE_ID = os.getenv("AIRTABLE_BASE_ID")

FIXTURES_TABLE = "Fixtures_Test_OpenLigaDB"
STATS_TABLE = "Team_Statistics"

BASE_URL = f"https://api.airtable.com/v0/{BASE_ID}"

HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Content-Type": "application/json"
}


def get_all_records(table_name):
    records = []
    offset = None

    while True:
        params = {"pageSize": 100}

        if offset:
            params["offset"] = offset

        response = requests.get(
            f"{BASE_URL}/{table_name}",
            headers=HEADERS,
            params=params,
            timeout=30
        )

        response.raise_for_status()
        data = response.json()

        records.extend(data.get("records", []))
        offset = data.get("offset")

        if not offset:
            break

    return records


def calculate_statistics(fixtures):
    teams = {}

    for record in fixtures:
        fields = record.get("fields", {})

        if fields.get("Status") != "Finished":
            continue

        home = fields.get("Home Team")
        away = fields.get("Away Team")
        home_goals = fields.get("Home Goals")
        away_goals = fields.get("Away Goals")

        if not home or not away:
            continue

        if not isinstance(home_goals, (int, float)):
            continue

        if not isinstance(away_goals, (int, float)):
            continue

        league = fields.get("League", "Bundesliga")
        season = fields.get("Season", 2024)

        for team in [home, away]:
            key = (team, league, season)

            if key not in teams:
                teams[key] = {
                    "Team": team,
                    "League": league,
                    "Season": season,
                    "Matches Played": 0,
                    "Wins": 0,
                    "Draws": 0,
                    "Losses": 0,
                    "Goals For": 0,
                    "Goals Against": 0,
                    "Home Matches": 0,
                    "Home Wins": 0,
                    "Home Draws": 0,
                    "Home Losses": 0,
                    "Home Goals For": 0,
                    "Home Goals Against": 0,
                    "Away Matches": 0,
                    "Away Wins": 0,
                    "Away Draws": 0,
                    "Away Losses": 0,
                    "Away Goals For": 0,
                    "Away Goals Against": 0,
                    "Data Source": "OpenLigaDB"
                }

        home_stats = teams[(home, league, season)]
        away_stats = teams[(away, league, season)]

        # Home team
        home_stats["Matches Played"] += 1
        home_stats["Home Matches"] += 1
        home_stats["Goals For"] += home_goals
        home_stats["Goals Against"] += away_goals
        home_stats["Home Goals For"] += home_goals
        home_stats["Home Goals Against"] += away_goals

        # Away team
        away_stats["Matches Played"] += 1
        away_stats["Away Matches"] += 1
        away_stats["Goals For"] += away_goals
        away_stats["Goals Against"] += home_goals
        away_stats["Away Goals For"] += away_goals
        away_stats["Away Goals Against"] += home_goals

        if home_goals > away_goals:
            home_stats["Wins"] += 1
            home_stats["Home Wins"] += 1
            away_stats["Losses"] += 1
            away_stats["Away Losses"] += 1

        elif home_goals < away_goals:
            away_stats["Wins"] += 1
            away_stats["Away Wins"] += 1
            home_stats["Losses"] += 1
            home_stats["Home Losses"] += 1

        else:
            home_stats["Draws"] += 1
            home_stats["Home Draws"] += 1
            away_stats["Draws"] += 1
            away_stats["Away Draws"] += 1

    for stats in teams.values():
        matches = stats["Matches Played"]

        stats["Avg Goals For"] = round(
            stats["Goals For"] / matches, 2
        )

        stats["Avg Goals Against"] = round(
            stats["Goals Against"] / matches, 2
        )

    return list(teams.values())


def save_statistics(statistics):
    total_created = 0
    total_updated = 0

    for i in range(0, len(statistics), 10):
        batch = statistics[i:i + 10]

        payload = {
            "performUpsert": {
                "fieldsToMergeOn": [
                    "Team",
                    "League",
                    "Season",
                ]
            },
            "records": [
                {"fields": stats} for stats in batch
            ]
        }

        response = requests.patch(
            f"{BASE_URL}/{STATS_TABLE}",
            headers=HEADERS,
            json=payload,
            timeout=30
        )

        response.raise_for_status()
        result = response.json()

        total_created += len(result.get("createdRecords", []))
        total_updated += len(result.get("updatedRecords", []))

        print(
            f"Batch {i // 10 + 1}: "
            f"Created {len(result.get('createdRecords', []))}, "
            f"Updated {len(result.get('updatedRecords', []))}"
        )

        time.sleep(0.25)

    return total_created, total_updated


def main():
    if not TOKEN or not BASE_ID:
        print("ERROR: Airtable credentials not found.")
        return

    try:
        print("Reading fixtures from Airtable...")

        fixtures = get_all_records(FIXTURES_TABLE)
        print("Fixtures downloaded:", len(fixtures))

        statistics = calculate_statistics(fixtures)
        print("Teams calculated:", len(statistics))

        created, updated = save_statistics(statistics)

        print("\nSYNCHRONIZATION COMPLETED!")
        print("Created:", created)
        print("Updated:", updated)
        print("Teams processed:", len(statistics))

    except requests.exceptions.RequestException as error:
        print("\nAirtable API error:", error)

        if error.response is not None:
            print(error.response.text)


if __name__ == "__main__":
    main()
