# Electra.AI

A Dash and Plotly dashboard for one household's electricity use. Explore daily
usage, monthly appliance shares, seven-day forecasts, device spikes and alerts.
The Readings page supports month and year filters and CSV export.

## Run locally

Use Python 3.12. From the project root, create a virtual environment:

```sh
python -m venv .venv
```

Activate it with `.\.venv\Scripts\Activate.ps1` in PowerShell or
`source .venv/bin/activate` on macOS or Linux. Then run:

```sh
python -m pip install -r requirements.txt
python app.py
```

Open [http://127.0.0.1:8050](http://127.0.0.1:8050).

## Data and methods

`Datasets/household_readings.csv` contains 724 synthetic daily readings for
one four-resident household with two AC units, from January 1, 2025 through
December 25, 2026. Appliance and total consumption values are in kWh.
Running `python generate_household.py` overwrites the CSV with the same sample data.

The forecast uses the median of the previous four matching weekdays. An alert
marks usage at least 15 kWh above that baseline. Device spikes have a rolling
Z-score above 5 over the previous 30 days (3 for the washing machine).
They are not confirmed equipment faults.
