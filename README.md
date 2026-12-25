# AI Betting Analyst

A Python-based football analytics project that uses statistical modeling to estimate match probabilities, calculate fair odds, and evaluate potential betting value against bookmaker odds.

The project currently focuses on the German Bundesliga and uses a Poisson-based model with Platt Scaling calibration.

**Project status:** Version 1.0 — Frozen for validation.

---

## Project Overview

The AI Betting Analyst aims to build a data-driven football analysis system that:

- Estimates expected goals for home and away teams.
- Calculates probabilities for match outcomes (1X2).
- Estimates Over/Under 2.5 goals probabilities.
- Converts probabilities into fair odds.
- Compares model estimates against bookmaker odds.
- Calculates Expected Value (EV).
- Evaluates prediction quality and historical betting performance.

The primary objective is to develop a transparent and reproducible analytical system rather than simply generate betting tips.

## Technologies Used

- **Python 3.13**
- Requests — API communication
- CSV — Data processing and storage
- Poisson Distribution — Goal probability modeling
- Platt Scaling — Probability calibration
- Airtable API — Historical match data storage
- OpenLigaDB — Football data source

The project primarily uses Python's standard library for data processing.

## Model Architecture

### 1. Data Collection

Historical Bundesliga match data is collected and organized by season.

The initial datasets include:

| Season | Matches |
|---|---:|
| 2023–24 | 306 |
| 2024–25 | 306 |
| 2025–26 | 306 |

### 2. Expected Goals

The model calculates expected goals (λ) for both teams using historical team statistics.

### 3. Poisson Probability Model

The Poisson distribution is used to estimate possible scorelines.

These probabilities are aggregated to calculate:

- Home Win
- Draw
- Away Win
- Over 2.5 Goals
- Under 2.5 Goals

### 4. Fair Odds and Expected Value

Model probabilities are converted into fair odds:

`Fair Odds = 1 / Probability`

Expected Value is then calculated using the model probability and available bookmaker odds.

### 5. Probability Calibration

Platt Scaling is applied to improve the calibration of Over/Under probabilities.

### 6. Walk-Forward Backtesting

The project uses chronological walk-forward evaluation.

Matches played on the same date are grouped together to reduce data leakage. Model statistics are updated only after the relevant match results become available.

---

## Version 1.0 — Evaluation Results

Version 1.0 uses the Poisson model with Platt Scaling.

The model was evaluated on the 2025–26 Bundesliga season as an independent test dataset.

### Prediction Performance

| Metric | Model | Baseline |
|---|---:|---:|
| Brier Score | 0.2300 | 0.2318 |
| ECE | 6.37% | 2.05% |
| AUC | 0.5743 | 0.4137 |

After Platt Scaling:

- Brier Score improved from 0.2300 to 0.2293.
- ECE improved from 6.37% to 5.3808%.
- AUC remained unchanged at 0.5743.

### Historical Betting Results

| Metric | Result |
|---|---:|
| Total selections | 612 |
| Positive selections | 214 |
| Negative selections | 398 |
| Average Expected Value | -4.86% |
| Over 2.5 ROI | +2.27% |
| Under 2.5 ROI | -20.72% |

These results show mixed performance. The overall average Expected Value was negative, and the Under 2.5 market produced a significant negative ROI in the evaluated sample.

**Important:** These results do not demonstrate consistent profitability or a proven betting edge.

---

## Project Structure

The main project files include:

| File | Description |
|---|---|
| `backtest_walk_forward.py` | Main walk-forward evaluation script |
| `backtest_two_seasons.py` | Initial two-season backtesting |
| `calculate_expected_goals.py` | Expected goals calculations |
| `calculate_team_statistics.py` | Team statistics calculations |
| `import_historical_odds.py` | Historical odds import |
| `requirements.txt` | Python dependencies |

Historical datasets, local outputs, credentials, and backup files are excluded from the public repository until their suitability for publication has been reviewed.

## Installation

Clone the repository:

```bash
git clone https://github.com/YOUR_USERNAME/AI-Betting-Analyst.git
cd AI-Betting-Analyst
```

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Some scripts require Airtable API credentials.

Configure the following environment variables before running them:

- `AIRTABLE_TOKEN`
- `AIRTABLE_BASE_ID`

Never store API keys or personal credentials directly in source code.

## Current Development Status

Version 1.0 is frozen during validation.

The current development priorities are:

1. Compare model probabilities against bookmaker implied probabilities after removing the overround.
2. Evaluate ROI stability across chronological periods.
3. Preserve independent testing without retraining or tuning on the test dataset.
4. Improve project documentation and reproducibility.

Any future model changes will be treated as a separate version and evaluated independently.

## Future Roadmap

### Phase 1 — Python Portfolio
- Organize and document the codebase.
- Publish the project on GitHub.
- Develop a historical performance dashboard.

### Phase 2 — Public Prediction Website
- Automate daily fixture collection.
- Generate daily match predictions.
- Display probabilities, fair odds, and historical performance.

### Phase 3 — SaaS Platform
- User accounts and subscription management.
- Premium analytics and alerts.
- Performance dashboards and transparent tracking.

## Disclaimer

This project is developed for educational, analytical, and software development purposes.

Predictions and statistical estimates are not guarantees of future outcomes. Historical performance does not guarantee future results. The project has not demonstrated consistent betting profitability.

---

**Built with Python | Football Analytics | Statistical Modeling | Data Analysis**