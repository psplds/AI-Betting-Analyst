import os
import requests
from itertools import groupby
import math
import csv
from datetime import datetime

import random
import math

TOKEN = os.getenv("AIRTABLE_TOKEN")
BASE_ID = os.getenv("AIRTABLE_BASE_ID")

HEADERS = {
    "Authorization": f"Bearer {TOKEN}"
}

TABLES = {
    "training": "Fixtures_Training_2023",
    "testing": "Fixtures_Test_OpenLigaDB"
}
PRIOR_MATCHES = 3

def get_all_fixtures(table_name):

    url = f"https://api.airtable.com/v0/{BASE_ID}/{table_name}"

    fixtures = []
    offset = None

    while True:

        params = {"pageSize": 100}

        if offset:
            params["offset"] = offset

        response = requests.get(
            url,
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

from collections import defaultdict


def build_historical_stats(fixtures):

    team_stats = defaultdict(lambda: {
        "home_matches": 0,
        "home_goals_for": 0,
        "home_goals_against": 0,
        "away_matches": 0,
        "away_goals_for": 0,
        "away_goals_against": 0
    })

    league_stats = {
        "home_matches": 0,
        "home_goals": 0,
        "away_matches": 0,
        "away_goals": 0
    }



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

        home_stats = team_stats[home]
        away_stats = team_stats[away]

        home_stats["home_matches"] += 1
        home_stats["home_goals_for"] += home_goals
        home_stats["home_goals_against"] += away_goals

        away_stats["away_matches"] += 1
        away_stats["away_goals_for"] += away_goals
        away_stats["away_goals_against"] += home_goals

        league_stats["home_matches"] += 1
        league_stats["home_goals"] += home_goals

        league_stats["away_matches"] += 1
        league_stats["away_goals"] += away_goals

    return team_stats, league_stats

def calculate_expected_goals(home, away, team_stats, league_stats):

    avg_home = (
        league_stats["home_goals"] /
        league_stats["home_matches"]
    )

    avg_away = (
        league_stats["away_goals"] /
        league_stats["away_matches"]
    )

    home_data = team_stats[home]
    away_data = team_stats[away]

    # Home team's attacking strength
    home_attack = (
        home_data["home_goals_for"] +
        PRIOR_MATCHES * avg_home
    ) / (
        home_data["home_matches"] + PRIOR_MATCHES
    )

    # Away team's defensive weakness
    away_defense = (
        away_data["away_goals_against"] +
        PRIOR_MATCHES * avg_home
    ) / (
        away_data["away_matches"] + PRIOR_MATCHES
    )

    # Away team's attacking strength
    away_attack = (
        away_data["away_goals_for"] +
        PRIOR_MATCHES * avg_away
    ) / (
        away_data["away_matches"] + PRIOR_MATCHES
    )

    # Home team's defensive weakness
    home_defense = (
        home_data["home_goals_against"] +
        PRIOR_MATCHES * avg_away
    ) / (
        home_data["home_matches"] + PRIOR_MATCHES
    )

    expected_home_goals = (
        home_attack * away_defense / avg_home
    )

    expected_away_goals = (
        away_attack * home_defense / avg_away
    )

    return expected_home_goals, expected_away_goals


def poisson_probability(goals, expected_goals):

    return (
        math.exp(-expected_goals) *
        expected_goals ** goals /
        math.factorial(goals)
    )


def calculate_match_probabilities(expected_home, expected_away):

    max_goals = 15

    home_probabilities = [
        poisson_probability(i, expected_home)
        for i in range(max_goals + 1)
    ]

    away_probabilities = [
        poisson_probability(i, expected_away)
        for i in range(max_goals + 1)
    ]

    home_win = 0
    draw = 0
    away_win = 0
    over_25 = 0
    under_25 = 0

    for home_goals in range(max_goals + 1):

        for away_goals in range(max_goals + 1):

            probability = (
                home_probabilities[home_goals] *
                away_probabilities[away_goals]
            )

            if home_goals > away_goals:
                home_win += probability

            elif home_goals == away_goals:
                draw += probability

            else:
                away_win += probability

            if home_goals + away_goals >= 3:
                over_25 += probability
            else:
                under_25 += probability

    return {
        "home_win": home_win,
        "draw": draw,
        "away_win": away_win,
        "over_25": over_25,
        "under_25": under_25
    }

def calculate_fair_odds(probability):

    if probability <= 0:
        return None

    return 1 / probability


def calculate_expected_value(probability, odds):

    if probability <= 0 or odds <= 0:
        return None

    return (probability * odds) - 1

def analyze_over_under(prediction, over_odds, under_odds):

    over_probability = prediction["prob_over_25"]
    under_probability = prediction["prob_under_25"]

    return {
        "over_fair_odds": calculate_fair_odds(over_probability),
        "under_fair_odds": calculate_fair_odds(under_probability),

        "over_ev": calculate_expected_value(
            over_probability,
            over_odds
        ),

        "under_ev": calculate_expected_value(
            under_probability,
            under_odds
        )
    }


def calculate_market_probabilities(over_odds, under_odds):

    if (
        not isinstance(over_odds, (int, float)) or
        not isinstance(under_odds, (int, float)) or
        over_odds <= 1 or
        under_odds <= 1
    ):
        return None

    implied_over = 1 / over_odds
    implied_under = 1 / under_odds

    total_probability = implied_over + implied_under

    market_over = implied_over / total_probability
    market_under = implied_under / total_probability

    return {
        "market_prob_over": market_over,
        "market_prob_under": market_under,
        "bookmaker_margin": total_probability - 1
    }


def evaluate_market_predictions(value_results):

    brier_total = 0
    log_loss_total = 0
    valid_matches = 0
    epsilon = 1e-15

    for match in value_results:

        market_data = calculate_market_probabilities(
            match.get("over_odds"),
            match.get("under_odds")
        )

        if market_data is None:
            continue

        market_probability = market_data["market_prob_over"]

        actual_home = match.get("actual_home")
        actual_away = match.get("actual_away")

        if market_probability is None:
            continue

        if not isinstance(actual_home, (int, float)):
            continue

        if not isinstance(actual_away, (int, float)):
            continue

        actual_result = (
            1 if actual_home + actual_away >= 3 else 0
        )

        market_probability = max(
            epsilon,
            min(1 - epsilon, market_probability)
        )

        brier = (
            market_probability - actual_result
        ) ** 2

        log_loss = -(
            actual_result * math.log(market_probability) +
            (1 - actual_result) * math.log(1 - market_probability)
        )

        brier_total += brier
        log_loss_total += log_loss
        valid_matches += 1

    if valid_matches == 0:
        print("No valid market predictions.")
        return None

    results = {
        "matches": valid_matches,
        "brier_score": brier_total / valid_matches,
        "log_loss": log_loss_total / valid_matches
    }

    print("\nMARKET PREDICTION PERFORMANCE")
    print("-----------------------------")
    print("Matches:", results["matches"])
    print("Brier Score:", round(results["brier_score"], 4))
    print("Log Loss:", round(results["log_loss"], 4))

    return results


def analyze_match_value(prediction, odds_data):

    match_key = (
        str(prediction["date"]).strip()[:10],
        prediction["home"].strip(),
        prediction["away"].strip()
)

    match_odds = odds_data.get(match_key)

    if match_odds is None:
        return None

    over_odds = match_odds["over_odds"]
    under_odds = match_odds["under_odds"]

    if over_odds is None or under_odds is None:
        return None

    analysis = analyze_over_under(
        prediction,
        over_odds,
        under_odds
    )

    return {
    "date": prediction["date"],
    "home": prediction["home"],
    "away": prediction["away"],
    "actual_home": prediction.get("actual_home"),
    "actual_away": prediction.get("actual_away"),
    "prob_over_25": prediction["prob_over_25"],
    "prob_under_25": prediction["prob_under_25"],
    "over_odds": over_odds,
    "under_odds": under_odds,
    **analysis
}

def analyze_all_matches(predictions, odds_data):

    value_results = []

    for prediction in predictions:

        result = analyze_match_value(
            prediction,
            odds_data
        )

        if result is not None:
            value_results.append(result)

    return value_results


def update_team_stats(fixtures, team_stats, league_stats):

    for record in fixtures:

        fields = record.get("fields", {})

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

        home_data = team_stats[home]
        away_data = team_stats[away]

        home_data["home_matches"] += 1
        home_data["home_goals_for"] += home_goals
        home_data["home_goals_against"] += away_goals

        away_data["away_matches"] += 1
        away_data["away_goals_for"] += away_goals
        away_data["away_goals_against"] += home_goals

        league_stats["home_matches"] += 1
        league_stats["home_goals"] += home_goals

        league_stats["away_matches"] += 1
        league_stats["away_goals"] += away_goals


def parse_fixture_date(date_text):

    date_text = date_text.strip()     
    try:
        return datetime.fromisoformat(
            date_text.replace("Z", "+00:00")
        )

    except ValueError:
        return datetime.strptime(
            date_text,
            "%d/%m/%Y"
        )
        
        
def run_walk_forward_test(fixtures, team_stats, league_stats):

    fixtures.sort(
    key=lambda x: parse_fixture_date(
        x.get("fields", {}).get("Date", "")
            )
    )
    
    predictions = []

    for date, matches in groupby(
    fixtures,
    key=lambda x: parse_fixture_date(
        x.get("fields", {}).get("Date", "")
    ).date()
):

        matches = list(matches)

        # Predict all matches at this timestamp
        for record in matches:

            fields = record.get("fields", {})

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

           
            baseline_home = (
                league_stats["home_goals"] /
                league_stats["home_matches"]
            )

            baseline_away = (
                league_stats["away_goals"] /
                league_stats["away_matches"]
            )           
           
            expected_home, expected_away = calculate_expected_goals(
                home,
                away,
                team_stats,
                league_stats
            )


            probabilities = calculate_match_probabilities(
                expected_home,
                expected_away
            )

            predictions.append({
                "date": date,
                "home": home,
                "away": away,
                "actual_home": home_goals,
                "actual_away": away_goals,
                "predicted_home": expected_home,
                "predicted_away": expected_away,
                "baseline_home": baseline_home,
                "baseline_away": baseline_away,
                "prob_home_win": probabilities["home_win"],
                "prob_draw": probabilities["draw"],
                "prob_away_win": probabilities["away_win"],
                "prob_over_25": probabilities["over_25"],
                "prob_under_25": probabilities["under_25"]
            })

        # Update statistics after all predictions at this timestamp
        update_team_stats(matches, team_stats, league_stats)

    return predictions


def evaluate_predictions(predictions):

    home_errors = []
    away_errors = []
    all_errors = []

    for prediction in predictions:

        home_error = (
            prediction["predicted_home"] -
            prediction["actual_home"]
        )

        away_error = (
            prediction["predicted_away"] -
            prediction["actual_away"]
        )

        home_errors.append(home_error)
        away_errors.append(away_error)

        all_errors.extend([home_error, away_error])

    home_mae = sum(abs(x) for x in home_errors) / len(home_errors)
    away_mae = sum(abs(x) for x in away_errors) / len(away_errors)

    home_rmse = math.sqrt(
        sum(x ** 2 for x in home_errors) / len(home_errors)
    )

    away_rmse = math.sqrt(
        sum(x ** 2 for x in away_errors) / len(away_errors)
    )

    total_mae = sum(abs(x) for x in all_errors) / len(all_errors)

    total_rmse = math.sqrt(
        sum(x ** 2 for x in all_errors) / len(all_errors)
    )

    return {
        "home_mae": home_mae,
        "away_mae": away_mae,
        "total_mae": total_mae,
        "home_rmse": home_rmse,
        "away_rmse": away_rmse,
        "total_rmse": total_rmse
    }

def evaluate_baseline(predictions):

    home_errors = []
    away_errors = []
    all_errors = []

    for prediction in predictions:

        home_error = (
            prediction["baseline_home"] -
            prediction["actual_home"]
        )

        away_error = (
            prediction["baseline_away"] -
            prediction["actual_away"]
        )

        home_errors.append(home_error)
        away_errors.append(away_error)

        all_errors.extend([home_error, away_error])

    home_mae = sum(abs(x) for x in home_errors) / len(home_errors)
    away_mae = sum(abs(x) for x in away_errors) / len(away_errors)

    home_rmse = math.sqrt(
        sum(x ** 2 for x in home_errors) / len(home_errors)
    )

    away_rmse = math.sqrt(
        sum(x ** 2 for x in away_errors) / len(away_errors)
    )

    total_mae = sum(abs(x) for x in all_errors) / len(all_errors)

    total_rmse = math.sqrt(
        sum(x ** 2 for x in all_errors) / len(all_errors)
    )

    return {
        "home_mae": home_mae,
        "away_mae": away_mae,
        "total_mae": total_mae,
        "home_rmse": home_rmse,
        "away_rmse": away_rmse,
        "total_rmse": total_rmse
    }

def evaluate_brier_1x2(predictions):

    total_score = 0

    for prediction in predictions:

        actual_home = prediction["actual_home"]
        actual_away = prediction["actual_away"]

        if actual_home > actual_away:
            result_home = 1
            result_draw = 0
            result_away = 0

        elif actual_home == actual_away:
            result_home = 0
            result_draw = 1
            result_away = 0

        else:
            result_home = 0
            result_draw = 0
            result_away = 1

        score = (
            (prediction["prob_home_win"] - result_home) ** 2 +
            (prediction["prob_draw"] - result_draw) ** 2 +
            (prediction["prob_away_win"] - result_away) ** 2
        )

        total_score += score

    return total_score / len(predictions)



def evaluate_brier_over_under(predictions):

    total_score = 0
    invalid_probabilities = 0

    for prediction in predictions:

        over_probability = prediction["prob_over_25"]
        under_probability = prediction["prob_under_25"]

        # Check probability validity
        if (
            over_probability < 0 or over_probability > 1 or
            under_probability < 0 or under_probability > 1 or
            abs(over_probability + under_probability - 1) > 0.0001
        ):
            invalid_probabilities += 1

        actual_total_goals = (
            prediction["actual_home"] +
            prediction["actual_away"]
        )

        actual_over = 1 if actual_total_goals >= 3 else 0

        score = (
            (over_probability - actual_over) ** 2 +
            (under_probability - (1 - actual_over)) ** 2
        )

        total_score += score

    print("Invalid probability pairs:", invalid_probabilities)

    return total_score / (len(predictions) * 2)


def evaluate_baseline_brier_over_under(predictions):

    total_score = 0

    for prediction in predictions:

        baseline_probabilities = calculate_match_probabilities(
            prediction["baseline_home"],
            prediction["baseline_away"]
        )

        actual_total_goals = (
            prediction["actual_home"] +
            prediction["actual_away"]
        )

        actual_over = 1 if actual_total_goals >= 3 else 0

        score = (
            (baseline_probabilities["over_25"] - actual_over) ** 2 +
            (baseline_probabilities["under_25"] - (1 - actual_over)) ** 2
        )

        total_score += score

    return total_score / (len(predictions) * 2)

def calibration_over_under(predictions):

    buckets = {}

    for i in range(0, 100, 10):
        buckets[i] = {
            "predicted": [],
            "actual": []
        }

    for prediction in predictions:

        probability = prediction["prob_over_25"] * 100

        actual_total_goals = (
            prediction["actual_home"] +
            prediction["actual_away"]
        )

        actual_result = 1 if actual_total_goals >= 3 else 0

        bucket = min(int(probability // 10) * 10, 90)

        buckets[bucket]["predicted"].append(probability)
        buckets[bucket]["actual"].append(actual_result)

    return buckets

def calculate_ece(buckets):

    total_predictions = 0
    ece = 0

    for bucket in buckets.values():

        count = len(bucket["predicted"])

        if count == 0:
            continue

        average_predicted = (
            sum(bucket["predicted"]) / count
        ) / 100

        average_actual = (
            sum(bucket["actual"]) / count
        )

        ece += count * abs(
            average_predicted - average_actual
        )

        total_predictions += count

    if total_predictions == 0:
        return 0

    return ece / total_predictions

def calibration_baseline_over_under(predictions):

    buckets = {}

    for i in range(0, 100, 10):
        buckets[i] = {
            "predicted": [],
            "actual": []
        }

    for prediction in predictions:

        baseline_probabilities = calculate_match_probabilities(
            prediction["baseline_home"],
            prediction["baseline_away"]
        )

        probability = baseline_probabilities["over_25"] * 100

        actual_total_goals = (
            prediction["actual_home"] +
            prediction["actual_away"]
        )

        actual_result = 1 if actual_total_goals >= 3 else 0

        bucket = min(int(probability // 10) * 10, 90)

        buckets[bucket]["predicted"].append(probability)

        buckets[bucket]["actual"].append(actual_result)

    return buckets


def calculate_ece(buckets):

    total_matches = sum(
        len(data["predicted"])
        for data in buckets.values()
    )

    if total_matches == 0:
        return 0

    ece = 0

    for data in buckets.values():

        count = len(data["predicted"])

        if count == 0:
            continue

        avg_predicted = (
            sum(data["predicted"]) / count
        )

        actual_rate = (
            sum(data["actual"]) / count * 100
        )

        calibration_error = abs(
            avg_predicted - actual_rate
        )

        ece += (
            count / total_matches
        ) * calibration_error

    return ece


def calculate_roc_auc(scores, actual_results):

    positive_scores = []
    negative_scores = []

    for score, actual in zip(scores, actual_results):

        if actual == 1:
            positive_scores.append(score)

        else:
            negative_scores.append(score)

    if not positive_scores or not negative_scores:
        return None

    wins = 0
    ties = 0

    for positive in positive_scores:

        for negative in negative_scores:

            if positive > negative:
                wins += 1

            elif positive == negative:
                ties += 1

    total_pairs = (
        len(positive_scores) *
        len(negative_scores)
    )

    auc = (wins + 0.5 * ties) / total_pairs

    return auc


def bootstrap_roc_auc_comparison(
    model_scores,
    baseline_scores,
    actual_results,
    iterations=1000,
    seed=42
):

    rng = random.Random(seed)

    total = len(actual_results)

    model_auc_values = []
    baseline_auc_values = []
    difference_values = []

    for _ in range(iterations):

        indices = [
            rng.randrange(total)
            for _ in range(total)
        ]

        sample_actual = [
            actual_results[i]
            for i in indices
        ]

        sample_model = [
            model_scores[i]
            for i in indices
        ]

        sample_baseline = [
            baseline_scores[i]
            for i in indices
        ]

        model_auc = calculate_roc_auc(
            sample_model,
            sample_actual
        )

        baseline_auc = calculate_roc_auc(
            sample_baseline,
            sample_actual
        )

        if model_auc is None or baseline_auc is None:
            continue

        model_auc_values.append(model_auc)
        baseline_auc_values.append(baseline_auc)

        difference_values.append(
            model_auc - baseline_auc
        )

    def confidence_interval(values):

        values = sorted(values)

        lower_index = int(0.025 * (len(values) - 1))
        upper_index = int(0.975 * (len(values) - 1))

        return (
            values[lower_index],
            values[upper_index]
        )

    return {
        "model_ci": confidence_interval(model_auc_values),
        "baseline_ci": confidence_interval(baseline_auc_values),
        "difference_ci": confidence_interval(difference_values),
        "valid_iterations": len(difference_values)
    }




def save_calibration_csv(buckets):

    with open("calibration_results.csv", "w", newline="", encoding="utf-8") as file:

        writer = csv.writer(file)

        writer.writerow([
            "Range",
            "Matches",
            "Avg Predicted",
            "Actual Rate"
        ])

        for bucket, values in buckets.items():

            count = len(values["predicted"])

            if count == 0:
                continue

            avg_predicted = sum(values["predicted"]) / count
            actual_rate = sum(values["actual"]) / count * 100

            writer.writerow([
                f"{bucket}-{bucket + 10}%",
                count,
                round(avg_predicted, 2),
                round(actual_rate, 2)
            ])

    print("\nCalibration results saved to calibration_results.csv")


def save_predictions_csv(predictions):

    with open("match_predictions.csv", "w", newline="", encoding="utf-8-sig") as file:

        writer = csv.writer(file)

        writer.writerow([
            "Date",
            "Home Team",
            "Away Team",
            "Actual Home Goals",
            "Actual Away Goals",
            "Predicted Home Goals",
            "Predicted Away Goals",
            "Home Win %",
            "Draw %",
            "Away Win %",
            "Over 2.5 %",
            "Under 2.5 %"
        ])

        for prediction in predictions:

            writer.writerow([
                prediction["date"],
                prediction["home"],
                prediction["away"],
                prediction["actual_home"],
                prediction["actual_away"],
                round(prediction["predicted_home"], 3),
                round(prediction["predicted_away"], 3),
                round(prediction["prob_home_win"] * 100, 2),
                round(prediction["prob_draw"] * 100, 2),
                round(prediction["prob_away_win"] * 100, 2),
                round(prediction["prob_over_25"] * 100, 2),
                round(prediction["prob_under_25"] * 100, 2)
            ])

    print("\nMatch predictions saved to match_predictions.csv")

def save_value_bets_csv(value_results):

    if not value_results:
        print("\nNo matches with available odds.")
        return

    with open("value_bets.csv", "w", newline="", encoding="utf-8-sig") as file:

        fieldnames = [
            "Date",
            "Home Team",
            "Away Team",
            "Actual Home Goals",
            "Actual Away Goals",
            "Over Probability",
            "Under Probability",
            "Over Odds",
            "Under Odds",
            "Over Fair Odds",
            "Under Fair Odds",
            "Over EV",
            "Under EV"
        ]

        writer = csv.DictWriter(file, fieldnames=fieldnames)

        writer.writeheader()

        for result in value_results:

            writer.writerow({
                "Date": result["date"],
                "Home Team": result["home"],
                "Away Team": result["away"],
                "Actual Home Goals": result["actual_home"],
                "Actual Away Goals": result["actual_away"],
                "Over Probability": result["prob_over_25"],
                "Under Probability": result["prob_under_25"],
                "Over Odds": result["over_odds"],
                "Under Odds": result["under_odds"],
                "Over Fair Odds": result["over_fair_odds"],
                "Under Fair Odds": result["under_fair_odds"],
                "Over EV": result["over_ev"],
                "Under EV": result["under_ev"]
            })

    print(f"\nValue bets saved: {len(value_results)}")


def create_odds_template():
    if os.path.exists("match_odds.csv"):
        print("\nExisting odds file found. Keeping current data.")
        return
    with open("match_predictions.csv", "r", encoding="utf-8-sig") as file:

        reader = csv.DictReader(file)

        with open("match_odds.csv", "w", newline="", encoding="utf-8-sig") as output:

            writer = csv.writer(output)

            writer.writerow([
                "Date",
                "Home Team",
                "Away Team",
                "Over Odds",
                "Under Odds"
            ])

            for row in reader:

                writer.writerow([
                    row["Date"],
                    row["Home Team"],
                    row["Away Team"],
                    "",
                    ""
                ])

    print("\nOdds template created with all matches.")

def load_match_odds():

    odds = {}

    with open("match_odds.csv", "r", encoding="utf-8-sig", newline="") as file:
        
        reader = csv.DictReader(file, delimiter="\t")

        for row in reader:

            date = row["Date"].strip()
            home = row["Home Team"].strip()
            away = row["Away Team"].strip()

            over_text = row["Over Odds"].strip()
            under_text = row["Under Odds"].strip()

            try:
                over_odds = float(over_text.replace(",", ".")) if over_text else None
                under_odds = float(under_text.replace(",", ".")) if under_text else None

            except ValueError:
                continue

            odds[(date, home, away)] = {
                "over_odds": over_odds,
                "under_odds": under_odds
            }

    return odds

def load_match_odds_2526():

    odds = {}

    with open("match_odds_2526.csv", "r", encoding="utf-8-sig", newline="") as file:

        reader = csv.DictReader(file)

        for row in reader:

            date = row["Date"].strip()
            home = TEAM_NAME_MAPPING_2526.get(row["HomeTeam"].strip())
            away = TEAM_NAME_MAPPING_2526.get(row["AwayTeam"].strip())

            over_odds = float(row["Over Odds"])
            under_odds = float(row["Under Odds"])

            odds[(date, home, away)] = {
                "over_odds": over_odds,
                "under_odds": under_odds
            }

    return odds

TEAM_NAME_MAPPING_2526 = {
    "Augsburg": "FC Augsburg",
    "Bayern Munich": "FC Bayern München",
    "Dortmund": "Borussia Dortmund",
    "Ein Frankfurt": "Eintracht Frankfurt",
    "FC Koln": "1. FC Köln",
    "Freiburg": "SC Freiburg",
    "Hamburg": "Hamburg",
    "Heidenheim": "1. FC Heidenheim 1846",
    "Hoffenheim": "TSG Hoffenheim",
    "Leverkusen": "Bayer 04 Leverkusen",
    "M'gladbach": "Borussia Mönchengladbach",
    "Mainz": "1. FSV Mainz 05",
    "RB Leipzig": "RB Leipzig",
    "St Pauli": "St Pauli",
    "Stuttgart": "VfB Stuttgart",
    "Union Berlin": "1. FC Union Berlin",
    "Werder Bremen": "SV Werder Bremen",
    "Wolfsburg": "VfL Wolfsburg"
}

def load_fixtures_2526():

    fixtures = []

    with open("D1_2526.csv", "r", encoding="utf-8-sig", newline="") as file:

        reader = csv.DictReader(file)

        for row in reader:

            date = row["Date"].strip()
            home = row["HomeTeam"].strip()
            away = row["AwayTeam"].strip()
            home = TEAM_NAME_MAPPING_2526.get(row["HomeTeam"].strip())
            away = TEAM_NAME_MAPPING_2526.get(row["AwayTeam"].strip())
            home_goals = row["FTHG"].strip()
            away_goals = row["FTAG"].strip()

            if not home_goals or not away_goals:
                continue

            fixtures.append({
                "fields": {
                    "Date": date,
                    "Home Team": home,
                    "Away Team": away,
                    "Home Goals": int(home_goals),
                    "Away Goals": int(away_goals),
                    "Status": "Finished"
                }
            })

    print("\n2025-26 FIXTURES")
    print("-------------------------")
    print("Finished matches loaded:", len(fixtures))

    return fixtures

def import_odds_2526():

    odds = {}

    with open("D1_2526.csv", "r", encoding="utf-8-sig", newline="") as file:

        reader = csv.DictReader(file)

        for row in reader:

            date = datetime.strptime(
                row["Date"].strip(),
                "%d/%m/%Y"
            ).strftime("%Y-%m-%d")

            home = TEAM_NAME_MAPPING_2526.get(
                row["HomeTeam"].strip()
            )

            away = TEAM_NAME_MAPPING_2526.get(
                row["AwayTeam"].strip()
            )

            over_text = row["AvgC>2.5"].strip()
            under_text = row["AvgC<2.5"].strip()

            try:
                over_odds = float(over_text) if over_text else None
                under_odds = float(under_text) if under_text else None

            except ValueError:
                continue

            if over_odds is None or under_odds is None:
                continue

            odds[(date, home, away)] = {
                "over_odds": over_odds,
                "under_odds": under_odds
            }

    with open("match_odds_2526.csv", "w", encoding="utf-8", newline="") as file:

        fieldnames = [
            "Date",
            "Home Team",
            "Away Team",
            "Over Odds",
            "Under Odds"
        ]

        writer = csv.DictWriter(file, fieldnames=fieldnames)

        writer.writeheader()

        for (date, home, away), values in odds.items():

            writer.writerow({
                "Date": date,
                "Home Team": home,
                "Away Team": away,
                "Over Odds": values["over_odds"],
                "Under Odds": values["under_odds"]
            })

    print("\n2025-26 HISTORICAL ODDS IMPORT")
    print("--------------------------------")
    print("Matches imported:", len(odds))
    return odds


def analyze_probability_distribution(probabilities, label):

    if not probabilities:
        print("No probabilities available.")
        return

    mean = sum(probabilities) / len(probabilities)

    variance = sum(
        (p - mean) ** 2 for p in probabilities
    ) / len(probabilities)

    standard_deviation = variance ** 0.5

    print(f"\n{label} PROBABILITY DISTRIBUTION")
    print("--------------------------------")

    print("Matches:", len(probabilities))
    print("Minimum:", round(min(probabilities) * 100, 2), "%")
    print("Maximum:", round(max(probabilities) * 100, 2), "%")
    print("Average:", round(mean * 100, 2), "%")
    print("Standard Deviation:", round(standard_deviation * 100, 2))

def analyze_ev_statistics(value_results):

    positive_ev = 0
    negative_ev = 0
    zero_ev = 0
    above_5 = 0
    above_10 = 0

    all_ev = []

    for result in value_results:

        for key in ["over_ev", "under_ev"]:

            ev = result.get(key)

            if ev is None:
                continue

            all_ev.append(ev)

            if ev > 0:
                positive_ev += 1

            elif ev < 0:
                negative_ev += 1

            else:
                zero_ev += 1

            if ev > 0.05:
                above_5 += 1

            if ev > 0.10:
                above_10 += 1

    average_ev = sum(all_ev) / len(all_ev) if all_ev else 0

    print("\nEXPECTED VALUE STATISTICS")
    print("-------------------------")

    print("Total selections:", len(all_ev))
    print("Positive EV:", positive_ev)
    print("Negative EV:", negative_ev)
    print("Zero EV:", zero_ev)
    print("EV above 5%:", above_5)
    print("EV above 10%:", above_10)
    print("Average EV:", round(average_ev * 100, 2), "%")


def backtest_ev_strategy(value_results):

    ev_ranges = [
        (0.00, 0.01, "0% - 1%"),
        (0.01, 0.02, "1% - 2%"),
        (0.02, 0.03, "2% - 3%"),
        (0.03, 0.04, "3% - 4%"),
        (0.04, 0.05, "4% - 5%"),
        (0.05, 0.10, "5% - 10%"),
        (0.10, None, "10% και άνω")
    ]

    print("\nHISTORICAL BETTING BACKTEST")
    print("--------------------------------")

    for market in ["over", "under"]:

        print("\n==========", market.upper(), "==========")

        for lower, upper, label in ev_ranges:

            bets = 0
            wins = 0
            losses = 0
            profit = 0

            for result in value_results:

                actual_home = result["actual_home"]
                actual_away = result["actual_away"]

                if actual_home is None or actual_away is None:
                    continue

                total_goals = actual_home + actual_away

                if market == "over":
                    ev = result["over_ev"]
                    odds = result["over_odds"]
                else:
                    ev = result["under_ev"]
                    odds = result["under_odds"]

                if ev < lower:
                    continue

                if upper is not None and ev >= upper:
                    continue

                bets += 1

                if market == "over" and total_goals >= 3:
                    wins += 1
                    profit += odds - 1

                elif market == "under" and total_goals <= 2:
                    wins += 1
                    profit += odds - 1

                else:
                    losses += 1
                    profit -= 1

            roi = (profit / bets * 100) if bets > 0 else 0

            print("\nEV Range:", label)
            print("Total Bets:", bets)
            print("Wins:", wins)
            print("Losses:", losses)
            print("Profit:", round(profit, 2), "units")
            print("ROI:", round(roi, 2), "%")


def analyze_market_performance(value_results):

    print("\nOVERALL MARKET PERFORMANCE")
    print("----------------------------")

    for market in ["over", "under"]:

        bets = 0
        wins = 0
        losses = 0
        profit = 0

        for result in value_results:

            ev = result[f"{market}_ev"]
            odds = result[f"{market}_odds"]

            actual_home = result["actual_home"]
            actual_away = result["actual_away"]

            if ev is None or odds is None:
                continue

            if ev <= 0:
                continue

            if actual_home is None or actual_away is None:
                continue

            total_goals = actual_home + actual_away

            bets += 1

            if market == "over" and total_goals >= 3:
                wins += 1
                profit += odds - 1

            elif market == "under" and total_goals <= 2:
                wins += 1
                profit += odds - 1

            else:
                losses += 1
                profit -= 1

        roi = (profit / bets * 100) if bets > 0 else 0

        print("\n", market.upper())
        print("Bets:", bets)
        print("Wins:", wins)
        print("Losses:", losses)
        print("Profit:", round(profit, 2), "units")
        print("ROI:", round(roi, 2), "%")

def backtest_cumulative_ev(value_results):

    thresholds = [0.01, 0.02, 0.03, 0.05, 0.10]

    print("\nCUMULATIVE EV BACKTEST")
    print("----------------------")

    for market in ["over", "under"]:

        print("\n==========", market.upper(), "==========")

        for threshold in thresholds:

            bets = 0
            wins = 0
            losses = 0
            profit = 0

            for result in value_results:

                ev = result[f"{market}_ev"]
                odds = result[f"{market}_odds"]

                actual_home = result["actual_home"]
                actual_away = result["actual_away"]

                if ev is None or odds is None:
                    continue

                if ev < threshold:
                    continue

                if actual_home is None or actual_away is None:
                    continue

                total_goals = actual_home + actual_away

                bets += 1

                if market == "over" and total_goals >= 3:
                    wins += 1
                    profit += odds - 1

                elif market == "under" and total_goals <= 2:
                    wins += 1
                    profit += odds - 1

                else:
                    losses += 1
                    profit -= 1

            roi = (profit / bets * 100) if bets > 0 else 0

            print("\nEV >=", threshold * 100, "%")
            print("Bets:", bets)
            print("Wins:", wins)
            print("Losses:", losses)
            print("Profit:", round(profit, 2), "units")
            print("ROI:", round(roi, 2), "%")


def sigmoid(z):

    if z >= 0:
        return 1 / (1 + math.exp(-z))

    else:
        exp_z = math.exp(z)
        return exp_z / (1 + exp_z)
    
    
def logit(p):

    p = max(0.000001, min(0.999999, p))

    return math.log(p / (1 - p))


def fit_platt_scaling(probabilities, actual_results, iterations=100):

    x_values = [logit(p) for p in probabilities]

    a = 1.0
    b = 0.0

    for _ in range(iterations):

        gradient_a = 0
        gradient_b = 0

        hessian_aa = 0
        hessian_ab = 0
        hessian_bb = 0

        for x, y in zip(x_values, actual_results):

            predicted = sigmoid(a * x + b)

            error = predicted - y

            weight = predicted * (1 - predicted)

            gradient_a += error * x
            gradient_b += error

            hessian_aa += weight * x * x
            hessian_ab += weight * x
            hessian_bb += weight

        determinant = (
            hessian_aa * hessian_bb -
            hessian_ab * hessian_ab
        )

        if abs(determinant) < 1e-12:
            break

        delta_a = (
            hessian_bb * gradient_a -
            hessian_ab * gradient_b
        ) / determinant

        delta_b = (
            hessian_aa * gradient_b -
            hessian_ab * gradient_a
        ) / determinant

        a -= delta_a
        b -= delta_b

        if abs(delta_a) < 1e-8 and abs(delta_b) < 1e-8:
            break

    return a, b

def apply_platt_scaling(probability, a, b):

    x = logit(probability)

    calibrated_probability = sigmoid(a * x + b)

    return calibrated_probability

def main():

    if not TOKEN or not BASE_ID:
        print("Airtable credentials not found.")
        return

    print("\nDownloading training season...")

    training_fixtures = get_all_fixtures(TABLES["training"])

    training_finished = [
        record for record in training_fixtures
        if record.get("fields", {}).get("Status") == "Finished"
    ]

    print("Training matches:", len(training_finished))

    team_stats, league_stats = build_historical_stats(training_finished)
    print("\n2024-25 TEAMS")

    for team in sorted(team_stats.keys()):
        print(team)

    print("Total teams:", len(team_stats))
    print("Historical teams:", len(team_stats))

    print("\nDownloading testing season...")

    testing_fixtures = get_all_fixtures(TABLES["testing"])

    testing_finished = [
        record for record in testing_fixtures
        if record.get("fields", {}).get("Status") == "Finished"
    ]
    print("\nDATE FORMAT CHECK")
    print("-----------------")

    for record in testing_finished[:10]:
        print(record.get("fields", {}).get("Date"))


    print("Testing matches:", len(testing_finished))

    print("\nRAW AIRTABLE TESTING TEAMS")
    print("-------------------------")

    testing_teams = set()

    for record in testing_finished:
        fields = record.get("fields", {})

        home = fields.get("Home Team")
        away = fields.get("Away Team")

        if home:
            testing_teams.add(home.strip())

        if away:
            testing_teams.add(away.strip())

    for team in sorted(testing_teams):
        print(team)

    print("\nTotal teams:", len(testing_teams))   

    historical_teams = set(team_stats.keys())

    print("\nTEAMS MISSING FROM HISTORICAL STATS")
    print("----------------------------------")

    missing_teams = testing_teams - historical_teams

    for team in sorted(missing_teams):
        print(team)

    print("\nMissing teams:", len(missing_teams))

    valid_matches = 0
    missing_teams = 0
    invalid_goals = 0

    for record in testing_finished:

        fields = record.get("fields", {})

        home = fields.get("Home Team")
        away = fields.get("Away Team")

        home_goals = fields.get("Home Goals")
        away_goals = fields.get("Away Goals")

        if not home or not away:
            missing_teams += 1
            continue

        if not isinstance(home_goals, (int, float)):
            invalid_goals += 1
            continue

        if not isinstance(away_goals, (int, float)):
            invalid_goals += 1
            continue

        valid_matches += 1

    print("Valid matches:", valid_matches)
    print("Matches with missing teams:", missing_teams)
    print("Matches with invalid goals:", invalid_goals)

    print("\nRunning walk-forward test...")

    predictions = run_walk_forward_test(
        testing_finished,
        team_stats,
        league_stats
    )

    # Prepare data for Platt Scaling training

    calibration_probabilities = []
    calibration_results = []

    for prediction in predictions:

        probability = prediction["prob_over_25"]

        actual_result = (
            1 if prediction["actual_home"] +
            prediction["actual_away"] >= 3 else 0
        )

        calibration_probabilities.append(probability)
        calibration_results.append(actual_result)

    # Train Platt Scaling

    platt_a, platt_b = fit_platt_scaling(
        calibration_probabilities,
        calibration_results
    )

    print("\nPLATT SCALING PARAMETERS")
    print("------------------------")
    print(f"a: {platt_a:.6f}")
    print(f"b: {platt_b:.6f}")


    over_count = 0
    under_count = 0

    for prediction in predictions:

        total_goals = (
            prediction["actual_home"] +
            prediction["actual_away"]
        )

        if total_goals >= 3:
            over_count += 1
        else:
            under_count += 1

    print("\n2024-25 CALIBRATION DATA CHECK")
    print("------------------------------")
    print("Total matches:", len(predictions))
    print("Over 2.5:", over_count)
    print("Under 2.5:", under_count)    


    print("\nWalk-forward test completed.")

    print("Total predictions:", len(predictions))

    for prediction in predictions:

            total_1x2 = (
                prediction["prob_home_win"] +
                prediction["prob_draw"] +
                prediction["prob_away_win"]
            )

            total_goals = (
                prediction["prob_over_25"] +
                prediction["prob_under_25"]
            )

            if abs(total_1x2 - 1) > 0.001 or abs(total_goals - 1) > 0.001:
                print("Probability error:", prediction["home"], "vs", prediction["away"])


    if predictions:

        results = evaluate_predictions(predictions)

        print("\nMODEL PERFORMANCE")
        print("-------------------------")

        print("Home MAE:", round(results["home_mae"], 3))
        print("Away MAE:", round(results["away_mae"], 3))
        print("Total MAE:", round(results["total_mae"], 3))

        print("Home RMSE:", round(results["home_rmse"], 3))
        print("Away RMSE:", round(results["away_rmse"], 3))
        print("Total RMSE:", round(results["total_rmse"], 3))

        baseline_results = evaluate_baseline(predictions)

        print("\nBASELINE PERFORMANCE")
        print("-------------------------")

        print("Home MAE:", round(baseline_results["home_mae"], 3))
        print("Away MAE:", round(baseline_results["away_mae"], 3))
        print("Total MAE:", round(baseline_results["total_mae"], 3))

        print("Home RMSE:", round(baseline_results["home_rmse"], 3))
        print("Away RMSE:", round(baseline_results["away_rmse"], 3))
        print("Total RMSE:", round(baseline_results["total_rmse"], 3))

        brier_1x2 = evaluate_brier_1x2(predictions)

        print("\n1X2 BRIER SCORE")
        print("-------------------------")
        print("Brier Score:", round(brier_1x2, 4))

        brier_over_under = evaluate_brier_over_under(predictions)

        calibration = calibration_over_under(predictions)
        
        baseline_brier_over_under = evaluate_baseline_brier_over_under(predictions)
       
        save_calibration_csv(calibration)
        save_predictions_csv(predictions)

        create_odds_template()

        odds_data = load_match_odds()
        print("\nODDS MATCHING CHECK")
        print("-------------------")

        prediction_keys = {
        (p["date"], p["home"], p["away"])
        for p in predictions
    }

        odds_keys = set(odds_data.keys())

        print("Prediction matches:", len(prediction_keys))
        print("Odds matches:", len(odds_keys))
        print("Exact matches:", len(prediction_keys & odds_keys))
        print("Predictions without odds:", len(prediction_keys - odds_keys))
        print("Odds without predictions:", len(odds_keys - prediction_keys))
        
        value_results = analyze_all_matches(
            predictions,
            odds_data
        )

        save_value_bets_csv(value_results)
        analyze_ev_statistics(value_results)
        backtest_ev_strategy(value_results)
        analyze_market_performance(value_results)
        backtest_cumulative_ev(value_results)
        
        
        
        print("\nOVER/UNDER 2.5 CALIBRATION")
        print("---------------------------------------------")
        print("Range       Matches   Avg Predicted   Actual Rate")



        for bucket, data in calibration.items():

            if len(data["predicted"]) == 0:
                continue

            avg_predicted = (
                sum(data["predicted"]) /
                len(data["predicted"])
            )

            actual_rate = (
                sum(data["actual"]) /
                len(data["actual"]) * 100
            )

            print(
                f"{bucket:02d}-{bucket + 10:02d}%"
                f"       {len(data['actual']):3d}"
                f"       {avg_predicted:6.2f}%"
                f"       {actual_rate:6.2f}%"
            )


        print("\nOVER/UNDER 2.5 BRIER SCORE")
        print("-------------------------")
        print("Model Brier Score:", round(brier_over_under, 4))
        print("Baseline Brier Score:", round(baseline_brier_over_under, 4))


    
    if predictions:
        print("\nFirst 5 predictions:")

        for prediction in predictions[:5]:
            print(
                prediction["home"],
                "vs",
                prediction["away"],
                "| Expected:",
                round(prediction["predicted_home"], 2),
                "-",
                round(prediction["predicted_away"], 2),
                "| Actual:",
                prediction["actual_home"],
                "-",
                prediction["actual_away"]
            )

    # 2025-26 OUT-OF-SAMPLE TEST

    print("\n2025-26 OUT-OF-SAMPLE TEST")
    print("-------------------------")

    fixtures_2526 = load_fixtures_2526()

    odds_2526 = import_odds_2526()
    
    print("\n2025-26 ODDS CHECK")
    print("-------------------------")
    print("Odds loaded:", len(odds_2526))
    
    

    predictions_2526 = run_walk_forward_test(
        fixtures_2526,
        team_stats,
        league_stats
    )
    

    # Apply Platt Scaling to 2025-26 predictions

    calibrated_predictions_2526 = []

    for prediction in predictions_2526:

        calibrated_probability = apply_platt_scaling(
            prediction["prob_over_25"],
            platt_a,
            platt_b
        )

        calibrated_prediction = prediction.copy()

        calibrated_prediction["prob_over_25"] = calibrated_probability
        calibrated_prediction["prob_under_25"] = 1 - calibrated_probability

        calibrated_predictions_2526.append(calibrated_prediction)
        
        

    print("\nPLATT SCALING APPLIED")
    print("---------------------")
    print(f"Calibrated predictions: {len(calibrated_predictions_2526)}")


    # Compare original and calibrated Brier Scores

    original_brier = evaluate_brier_over_under(
        predictions_2526
    )

    calibrated_brier = evaluate_brier_over_under(
        calibrated_predictions_2526
    )

    print("\nPLATT SCALING BRIER COMPARISON")
    print("--------------------------------")

    print(f"Original Brier:   {original_brier:.4f}")
    print(f"Calibrated Brier: {calibrated_brier:.4f}")

    print(
        f"Improvement: {(original_brier - calibrated_brier):.4f}"
    )
    
        # Compare original and calibrated ECE

    original_ece = calculate_ece(
        calibration_over_under(predictions_2526)
    )

    calibrated_ece = calculate_ece(
        calibration_over_under(calibrated_predictions_2526)
    )

    print("\nPLATT SCALING ECE COMPARISON")
    print("--------------------------------")

    print(f"Original ECE:   {original_ece:.4f}")
    print(f"Calibrated ECE: {calibrated_ece:.4f}")

    print(
        f"Improvement: {(original_ece - calibrated_ece):.4f}"
    )
    
        # 2025-26 ROC-AUC EVALUATION

    actual_results_2526 = []

    model_scores_2526 = []
    baseline_scores_2526 = []
    
    
    for prediction in predictions_2526:

        actual_total_goals = (
            prediction["actual_home"] +
            prediction["actual_away"]
        )

        actual_over = 1 if actual_total_goals >= 3 else 0

        actual_results_2526.append(actual_over)

        model_scores_2526.append(
            prediction["prob_over_25"]
        )

        baseline_probabilities = calculate_match_probabilities(
            prediction["baseline_home"],
            prediction["baseline_away"]
        )

        baseline_scores_2526.append(
            baseline_probabilities["over_25"]
        )
    
    analyze_probability_distribution(
    baseline_scores_2526,
    "BASELINE"
)

    analyze_probability_distribution(
    model_scores_2526,
    "MODEL"
)
        
    model_roc_auc_2526 = calculate_roc_auc(
        model_scores_2526,
        actual_results_2526
    )

    baseline_roc_auc_2526 = calculate_roc_auc(
        baseline_scores_2526,
        actual_results_2526
    )
    
    bootstrap_results_2526 = bootstrap_roc_auc_comparison(
        model_scores_2526,
        baseline_scores_2526,
        actual_results_2526,
        iterations=1000,
        seed=42
    )

    print("\n2025-26 ROC-AUC BOOTSTRAP RESULTS")
    print("--------------------------------")

    print(
        "Valid iterations:",
        bootstrap_results_2526["valid_iterations"]
    )

    print(
        "Model 95% CI:",
        tuple(
            round(x, 4)
            for x in bootstrap_results_2526["model_ci"]
        )
    )

    print(
        "Baseline 95% CI:",
        tuple(
            round(x, 4)
            for x in bootstrap_results_2526["baseline_ci"]
        )
    )

    print(
        "Model - Baseline 95% CI:",
        tuple(
            round(x, 4)
            for x in bootstrap_results_2526["difference_ci"]
        )
    )

    print("\n2025-26 ROC-AUC COMPARISON")
    print("--------------------------------")

    print(
        "Model ROC-AUC:",
        round(model_roc_auc_2526, 4)
    )

    print(
        "Baseline ROC-AUC:",
        round(baseline_roc_auc_2526, 4)
    )            
    
    
    # 2025-26 PREDICTION QUALITY

    brier_over_under_2526 = evaluate_brier_over_under(
        predictions_2526
    )

    baseline_brier_2526 = evaluate_baseline_brier_over_under(
        predictions_2526
    )

    calibration_2526 = calibration_over_under(
        predictions_2526
    )
    
    ece_2526 = calculate_ece(calibration_2526)
    
    baseline_calibration_2526 = calibration_baseline_over_under(
    predictions_2526
    )

    baseline_ece_2526 = calculate_ece(
    baseline_calibration_2526
    )

    print("\n2025-26 OVER/UNDER BRIER SCORE")
    print("--------------------------------")

    print(
        "Model Brier Score:",
        round(brier_over_under_2526, 4)
    )

    print(
        "Baseline Brier Score:",
        round(baseline_brier_2526, 4)
    )
    
    print(
        "Model ECE:",
        round(ece_2526, 2),
        "%"
    )
    
    print(
        "Baseline ECE:",
        round(baseline_ece_2526, 2),
    "%"
    )
    
        # Compare original and calibrated ROC-AUC

    actual_results_2526 = [
        1 if p["actual_home"] + p["actual_away"] >= 3 else 0
        for p in predictions_2526
    ]

    original_scores = [
        p["prob_over_25"]
        for p in predictions_2526
    ]

    calibrated_scores = [
        p["prob_over_25"]
        for p in calibrated_predictions_2526
    ]

    original_auc = calculate_roc_auc(
        original_scores,
        actual_results_2526
    )

    calibrated_auc = calculate_roc_auc(
        calibrated_scores,
        actual_results_2526
    )

    print("\nPLATT SCALING ROC-AUC COMPARISON")
    print("--------------------------------")

    print(f"Original ROC-AUC:   {original_auc:.4f}")
    print(f"Calibrated ROC-AUC: {calibrated_auc:.4f}")

    print("\n2025-26 OVER/UNDER CALIBRATION")
    print("---------------------------------------------")
    print("Range       Matches   Avg Predicted   Actual Rate")

    for bucket, data in calibration_2526.items():

        if len(data["predicted"]) == 0:
            continue

        avg_predicted = (
            sum(data["predicted"]) /
            len(data["predicted"])
        )

        actual_rate = (
            sum(data["actual"]) /
            len(data["actual"]) * 100
        )

        print(
            f"{bucket:02d}-{bucket + 10:02d}%"
            f"       {len(data['actual']):3d}"
            f"       {avg_predicted:6.2f}%"
            f"       {actual_rate:6.2f}%"
        )
        
    print("\n2025-26 MODEL VS BASELINE CALIBRATION")
    print("---------------------------------------------------------------")
    print(
        "Range   Model N  Model Pred  Model Actual  "
        "Baseline N  Base Pred  Base Actual"
    )

    for bucket in range(0, 100, 10):

        model_data = calibration_2526[bucket]
        baseline_data = baseline_calibration_2526[bucket]

        model_count = len(model_data["predicted"])
        baseline_count = len(baseline_data["predicted"])

        if model_count > 0:
            model_pred = sum(model_data["predicted"]) / model_count
            model_actual = (
                sum(model_data["actual"]) / model_count * 100
            )
        else:
            model_pred = 0
            model_actual = 0

        if baseline_count > 0:
            baseline_pred = (
                sum(baseline_data["predicted"]) / baseline_count
            )
            baseline_actual = (
                sum(baseline_data["actual"]) / baseline_count * 100
            )
        else:
            baseline_pred = 0
            baseline_actual = 0

        print(
            f"{bucket:02d}-{bucket + 10:02d}%"
            f"   {model_count:5d}"
            f"   {model_pred:7.2f}%"
            f"   {model_actual:7.2f}%"
            f"   {baseline_count:7d}"
            f"   {baseline_pred:7.2f}%"
            f"   {baseline_actual:7.2f}%"
        )

    
    prediction_keys_2526 = {
        (
            str(p["date"]).strip()[:10],
            p["home"].strip(),
            p["away"].strip()
        )
        for p in predictions_2526
    }

    odds_keys_2526 = set(odds_2526.keys())

    print("\n2025-26 ODDS MATCHING CHECK")
    print("-------------------------")
    print("Predictions:", len(prediction_keys_2526))
    print("Odds:", len(odds_keys_2526))
    print("Exact matches:", len(prediction_keys_2526 & odds_keys_2526))
    print("Predictions without odds:", len(prediction_keys_2526 - odds_keys_2526))
    print("Odds without predictions:", len(odds_keys_2526 - prediction_keys_2526))

    value_results_2526 = analyze_all_matches(
        predictions_2526,
        odds_2526
    )

    print("Predictions:", len(predictions_2526))
    print("Value results:", len(value_results_2526))

    

    print("\n========== ORIGINAL 2025-26 BACKTEST ==========")

    analyze_ev_statistics(value_results_2526)
    backtest_ev_strategy(value_results_2526)
    analyze_market_performance(value_results_2526)
    backtest_cumulative_ev(value_results_2526)

    # Analyze the same 2025-26 matches and odds using calibrated probabilities.
    calibrated_value_results_2526 = analyze_all_matches(
        calibrated_predictions_2526,
        odds_2526
    )

    print("\nCALIBRATED VALUE RESULTS")
    print("------------------------")
    print("Matches analyzed:", len(calibrated_value_results_2526))

    print("\n========== CALIBRATED 2025-26 BACKTEST ==========")

    analyze_ev_statistics(calibrated_value_results_2526)
    backtest_ev_strategy(calibrated_value_results_2526)
    analyze_market_performance(calibrated_value_results_2526)
    backtest_cumulative_ev(calibrated_value_results_2526)

def test_poisson():

    probabilities = calculate_match_probabilities(
        expected_home=1.8,
        expected_away=1.2
    )

    print("\nPOISSON TEST")
    print("-------------------------")

    print("Home Win:", round(probabilities["home_win"] * 100, 2), "%")
    print("Draw:", round(probabilities["draw"] * 100, 2), "%")
    print("Away Win:", round(probabilities["away_win"] * 100, 2), "%")

    print("Over 2.5:", round(probabilities["over_25"] * 100, 2), "%")
    print("Under 2.5:", round(probabilities["under_25"] * 100, 2), "%")
    print("\nFAIR ODDS TEST")
    print("-------------------------")

    test_probability = 0.60

    fair_odds = calculate_fair_odds(test_probability)

    print("Probability:", test_probability * 100, "%")
    print("Fair Odds:", round(fair_odds, 2))

    print("\nEXPECTED VALUE TEST")
    print("-------------------------")

    test_odds = 1.90

    expected_value = calculate_expected_value(
        test_probability,
        test_odds
    )

    print("Probability:", test_probability * 100, "%")
    print("Bookmaker Odds:", test_odds)
    print("Expected Value:", round(expected_value * 100, 2), "%")

    
    print("-------------------------")
    print("\nMATCH VALUE TEST")
    print("-------------------------")

    test_prediction = {
        "date": "2025-01-01",
        "home": "Test Home",
        "away": "Test Away",
        "prob_over_25": 0.60,
        "prob_under_25": 0.40
    }

    test_odds_data = {
        ("2025-01-01", "Test Home", "Test Away"): {
            "over_odds": 1.90,
            "under_odds": 2.10
        }
    }

    result = analyze_match_value(
        test_prediction,
        test_odds_data
    )

    print("Over Fair Odds:", round(result["over_fair_odds"], 2))
    print("Under Fair Odds:", round(result["under_fair_odds"], 2))
    print("Over EV:", round(result["over_ev"] * 100, 2), "%")
    print("Under EV:", round(result["under_ev"] * 100, 2), "%")
    
    
    print("\nMATCH ODDS CSV TEST")
    print("-------------------------")

    odds_data = load_match_odds()

    print("Matches loaded:", len(odds_data))
if __name__ == "__main__":
    test_poisson()
    main()
    

    
def check_2526_teams():

    teams = set()

    with open("D1_2526.csv", "r", encoding="utf-8-sig", newline="") as file:

        reader = csv.DictReader(file)

        for row in reader:
            teams.add(row["HomeTeam"].strip())
            teams.add(row["AwayTeam"].strip())

    print("\n2025-26 TEAMS")
    print("----------------")

    for team in sorted(teams):
        print(team)

    print("\nTotal teams:", len(teams))


test_fixtures = load_fixtures_2526()

print("\nTEAM MAPPING CHECK")
print("-------------------------")

teams_2526 = set()

for fixture in test_fixtures:
    fields = fixture["fields"]
    teams_2526.add(fields["Home Team"])
    teams_2526.add(fields["Away Team"])

for team in sorted(teams_2526):
    print(team)

print("\nTotal teams:", len(teams_2526))