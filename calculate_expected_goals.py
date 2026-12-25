
import os
import requests
from collections import defaultdict

TOKEN = os.getenv("AIRTABLE_TOKEN")
BASE_ID = os.getenv("AIRTABLE_BASE_ID")

TABLE_NAME = "Fixtures_Test_OpenLigaDB"
URL = f"https://api.airtable.com/v0/{BASE_ID}/{TABLE_NAME}"

HEADERS = {
    "Authorization": f"Bearer {TOKEN}"
}


def get_all_fixtures():
    fixtures = []
    offset = None

    while True:
        params = {"pageSize": 100}

        if offset:
            params["offset"] = offset

        response = requests.get(
            URL,
            headers=HEADERS,
            params=params,
            timeout=30
        )

        response.raise_for_status()
        data = response.json()

        fixtures.extend(data.get("records", []))
        offset = data.get("offset")

        if not offset:
            break

    return fixtures


def calculate_expected_goals(fixtures):
    from itertools import groupby

    PRIOR_MATCHES = 3

    team_stats = defaultdict(lambda: {
        "home_matches": 0,
        "home_goals_for": 0,
        "home_goals_against": 0,
        "away_matches": 0,
        "away_goals_for": 0,
        "away_goals_against": 0
    })

    league_stats = defaultdict(lambda: {
        "home_matches": 0,
        "home_goals": 0,
        "away_matches": 0,
        "away_goals": 0
    })

    results = []

    fixtures.sort(
        key=lambda x: x.get("fields", {}).get("Date", "")
    )

    for date, group in groupby(
        fixtures,
        key=lambda x: x.get("fields", {}).get("Date", "")
    ):
        current_matches = []

        for record in group:
            fields = record.get("fields", {})

            if fields.get("Status") != "Finished":
                continue

            home = fields.get("Home Team")
            away = fields.get("Away Team")
            league = fields.get("League")
            season = fields.get("Season")
            home_goals = fields.get("Home Goals")
            away_goals = fields.get("Away Goals")

            if not home or not away or not league:
                continue

            if not isinstance(home_goals, (int, float)):
                continue

            if not isinstance(away_goals, (int, float)):
                continue

            current_matches.append({
                "date": date,
                "home": home,
                "away": away,
                "league": league,
                "season": season,
                "home_goals": home_goals,
                "away_goals": away_goals
            })

        # Υπολογισμός με δεδομένα μόνο από προηγούμενους αγώνες.
        for match in current_matches:
            home = match["home"]
            away = match["away"]
            league = match["league"]
            season = match["season"]

            home_stats = team_stats[(home, league, season)]
            away_stats = team_stats[(away, league, season)]
            avg_stats = league_stats[(league, season)]

            if (
                avg_stats["home_matches"] > 0
                and avg_stats["away_matches"] > 0
            ):
                avg_home_goals = (
                    avg_stats["home_goals"]
                    / avg_stats["home_matches"]
                )

                avg_away_goals = (
                    avg_stats["away_goals"]
                    / avg_stats["away_matches"]
                )

                # Εξομάλυνση με αρχικό δείγμα 3 αγώνων.
                home_attack_goals = (
                    home_stats["home_goals_for"]
                    + PRIOR_MATCHES * avg_home_goals
                ) / (
                    home_stats["home_matches"] + PRIOR_MATCHES
                )

                away_defence_goals = (
                    away_stats["away_goals_against"]
                    + PRIOR_MATCHES * avg_home_goals
                ) / (
                    away_stats["away_matches"] + PRIOR_MATCHES
                )

                away_attack_goals = (
                    away_stats["away_goals_for"]
                    + PRIOR_MATCHES * avg_away_goals
                ) / (
                    away_stats["away_matches"] + PRIOR_MATCHES
                )

                home_defence_goals = (
                    home_stats["home_goals_against"]
                    + PRIOR_MATCHES * avg_away_goals
                ) / (
                    home_stats["home_matches"] + PRIOR_MATCHES
                )

                home_attack = home_attack_goals / avg_home_goals
                away_defence = away_defence_goals / avg_home_goals

                away_attack = away_attack_goals / avg_away_goals
                home_defence = home_defence_goals / avg_away_goals

                home_lambda = (
                    avg_home_goals * home_attack * away_defence
                )

                away_lambda = (
                    avg_away_goals * away_attack * home_defence
                )

                results.append({
                   "Date": match["date"],
                   "Home Team": home,
                   "Away Team": away,

                   "Home Expected Goals": round(home_lambda, 3),
                   "Away Expected Goals": round(away_lambda, 3),

                   "Baseline Home Goals": round(avg_home_goals, 3),
                   "Baseline Away Goals": round(avg_away_goals, 3),

                   "Actual Home Goals": match["home_goals"],
                   "Actual Away Goals": match["away_goals"]
                })

        # Ενημέρωση στατιστικών αφού υπολογιστούν όλοι οι αγώνες
        # της ίδιας ώρας.
        for match in current_matches:
            home = match["home"]
            away = match["away"]
            league = match["league"]
            season = match["season"]
            home_goals = match["home_goals"]
            away_goals = match["away_goals"]

            home_stats = team_stats[(home, league, season)]
            away_stats = team_stats[(away, league, season)]
            avg_stats = league_stats[(league, season)]

            home_stats["home_matches"] += 1
            home_stats["home_goals_for"] += home_goals
            home_stats["home_goals_against"] += away_goals

            away_stats["away_matches"] += 1
            away_stats["away_goals_for"] += away_goals
            away_stats["away_goals_against"] += home_goals

            avg_stats["home_matches"] += 1
            avg_stats["home_goals"] += home_goals

            avg_stats["away_matches"] += 1
            avg_stats["away_goals"] += away_goals

    return results

def main():
    if not TOKEN or not BASE_ID:
        print("Airtable credentials not found.")
        return

    try:
        print("Downloading fixtures...")
        fixtures = get_all_fixtures()

        print("Fixtures downloaded:", len(fixtures))

        results = calculate_expected_goals(fixtures)
        if results:
            home_errors = [
                r["Home Expected Goals"] - r["Actual Home Goals"]
                for r in results
            ]

            away_errors = [
                r["Away Expected Goals"] - r["Actual Away Goals"]
                for r in results
            ]

            home_mae = sum(abs(e) for e in home_errors) / len(home_errors)
            away_mae = sum(abs(e) for e in away_errors) / len(away_errors)

            home_rmse = (
                sum(e ** 2 for e in home_errors) / len(home_errors)
            ) ** 0.5

            away_rmse = (
                sum(e ** 2 for e in away_errors) / len(away_errors)
            ) ** 0.5

            print("\nBACKTESTING RESULTS")
            print("-------------------")
            print("Matches evaluated:", len(results))

            print("\nHOME TEAM")
            print("MAE:", round(home_mae, 3))
            print("RMSE:", round(home_rmse, 3))

            print("\nAWAY TEAM")
            print("MAE:", round(away_mae, 3))
            print("RMSE:", round(away_rmse, 3))

            print("\nOVERALL")
            overall_mae = (
                sum(abs(e) for e in home_errors + away_errors)
                / (len(home_errors) + len(away_errors))
            )

            overall_rmse = (
                sum(e ** 2 for e in home_errors + away_errors)
                / (len(home_errors) + len(away_errors))
            ) ** 0.5

            print("MAE:", round(overall_mae, 3))
            print("RMSE:", round(overall_rmse, 3))

            baseline_home_errors = [
                r["Baseline Home Goals"] - r["Actual Home Goals"]
                for r in results
            ]

            baseline_away_errors = [
                r["Baseline Away Goals"] - r["Actual Away Goals"]
                for r in results
            ]

            baseline_mae = (
                sum(abs(e) for e in baseline_home_errors + baseline_away_errors)
                / (len(baseline_home_errors) + len(baseline_away_errors))
            )

            baseline_rmse = (
                sum(e ** 2 for e in baseline_home_errors + baseline_away_errors)
                / (len(baseline_home_errors) + len(baseline_away_errors))
            ) ** 0.5

            print("\nBASELINE COMPARISON")
            print("-------------------")
            print("Baseline MAE:", round(baseline_mae, 3))
            print("Baseline RMSE:", round(baseline_rmse, 3))

            print("\nMODEL vs BASELINE")
            print("Model MAE:", round(overall_mae, 3))
            print("Baseline MAE:", round(baseline_mae, 3))
            print("Model RMSE:", round(overall_rmse, 3))
            print("Baseline RMSE:", round(baseline_rmse, 3))

        print("Expected goals calculated:", len(results))

        print("\nFirst 5 calculations:\n")

        print("First 5 calculations:")
        for result in results[:5]:
            print(result)

        print("\nLast 5 calculations:")
        for result in results[-5:]:
            print(result)
        home_values = [r["Home Expected Goals"] for r in results]
        away_values = [r["Away Expected Goals"] for r in results]

        print("\nMODEL SUMMARY")
        print("Home xG - Minimum:", min(home_values))
        print("Home xG - Maximum:", max(home_values))
        print("Home xG - Average:", round(sum(home_values) / len(home_values), 3))

        print("Away xG - Minimum:", min(away_values))
        print("Away xG - Maximum:", max(away_values))
        print("Away xG - Average:", round(sum(away_values) / len(away_values), 3))
        
    except requests.exceptions.RequestException as error:
        print("API error:", error)

        if error.response is not None:
            print(error.response.text)


if __name__ == "__main__":
    main()
