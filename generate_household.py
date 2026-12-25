"""Generate fictional household electricity readings, not utility or weather records."""
import csv
from datetime import date, timedelta
from math import cos, pi
from pathlib import Path
from random import Random

CSV_PATH = Path(__file__).resolve().parent / "Datasets" / "household_readings.csv"
END_DATES = [date(2025, 12, 31), date(2026, 12, 25)]
RESIDENTS = 4
AC_UNITS = 2
APPLIANCES = ["Fridge", "AC", "Fans", "Kitchen Appliances", "Washing Machine", "Other Appliances"]


def generate(end):
    start = date(end.year, 1, 1)
    rng = Random(end.year)
    for day in range((end - start).days + 1):
        when = start + timedelta(days=day)
        weekend = when.weekday() >= 5
        # A simulated cooling cycle peaking in late May, with daily variation.
        heat = (1 + cos(2 * pi * (day - 145) / 365)) / 2
        cooling = max(0, heat + rng.uniform(-0.16, 0.16))
        loads = {
            "Fridge": 0.95 + 0.45 * heat + rng.uniform(-0.1, 0.1),
            "AC": AC_UNITS * cooling * rng.uniform(3.5, 6.5) * (1.2 if weekend else 1),
            "Fans": (0.6 + cooling) * RESIDENTS * rng.uniform(0.28, 0.42),
            "Kitchen Appliances": RESIDENTS * rng.uniform(0.32, 0.58) + 0.4 * weekend,
            "Washing Machine": rng.uniform(0.45, 1.1) if weekend or rng.random() < 0.48 else 0,
            "Other Appliances": rng.uniform(0.8, 1.6) + RESIDENTS * 0.22,
        }
        # Occasional high-load days for testing forecast and device alerts.
        if day in (83, 152, 247):
            loads["AC"] += 18
        if day in (48, 206, 312):
            loads["Fridge"] += 1.6
        values = [round(loads[key], 2) for key in APPLIANCES]
        yield [when, RESIDENTS, AC_UNITS, "Synthetic",
               *values, round(sum(values), 2)]


if __name__ == "__main__":
    with CSV_PATH.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["Date", "Residents", "AC_Units", "Source", *APPLIANCES, "Total_Consumption"])
        for end in END_DATES:
            writer.writerows(generate(end))
