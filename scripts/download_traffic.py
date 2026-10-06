import requests
import csv
import os
from datetime import date, timedelta

URL = "https://data.cityofnewyork.us/resource/i4gi-tjb9.json"

# -----------------------------------
# Date range
# -----------------------------------

start_date = date(2025, 10, 1)
end_date = date(2026, 10, 1)

# -----------------------------------
# API settings
# -----------------------------------

limit = 50000

fields = [
    "speed",
    "travel_time",
    "data_as_of",
    "link_id",
    "link_points",
    "borough",
    "link_name"
]

# -----------------------------------
# Create folder for raw daily files
# -----------------------------------

output_folder = "raw_data"

os.makedirs(output_folder, exist_ok=True)

# -----------------------------------
# Loop through each day
# -----------------------------------

current_date = start_date

while current_date < end_date:

    next_date = current_date + timedelta(days=1)

    start = f"{current_date}T00:00:00"
    end = f"{next_date}T00:00:00"

    output_file = os.path.join(
        output_folder,
        f"traffic_{current_date}.csv"
    )

    print()
    print(f"Downloading {current_date}...")

    # IMPORTANT: reset offset for every new day
    offset = 0
    total_rows = 0

    with open(output_file, "w", newline="", encoding="utf-8") as f:

        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()

        while True:

            params = {
                "$select": ",".join(fields),
                "$where": (
                    f"data_as_of >= '{start}' "
                    f"AND data_as_of < '{end}'"
                ),
                "$order": "data_as_of,link_id",
                "$limit": limit,
                "$offset": offset
            }

            response = requests.get(
                URL,
                params=params,
                timeout=60
            )

            response.raise_for_status()

            rows = response.json()

            # No more rows for this day
            if not rows:
                break

            writer.writerows(rows)

            total_rows += len(rows)

            print(
                f"  Downloaded {len(rows)} rows "
                f"(total: {total_rows})"
            )

            # If fewer than 50,000 came back,
            # we know this was the final page.
            if len(rows) < limit:
                break

            offset += limit

    print(
        f"Finished {current_date}: "
        f"{total_rows} rows"
    )

    current_date = next_date

print()
print("All dates finished!")