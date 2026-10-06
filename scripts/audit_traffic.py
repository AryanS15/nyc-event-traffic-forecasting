import pandas as pd
import os
from datetime import date, timedelta

# --------------------------------------------------
# Settings
# --------------------------------------------------

RAW_FOLDER = "raw_data"
REPORT_FOLDER = "audit_reports"

START_DATE = date(2025, 10, 1)
END_DATE = date(2026, 10, 1)   # Inclusive

EXPECTED_COLUMNS = [
    "speed",
    "travel_time",
    "data_as_of",
    "link_id",
    "link_points",
    "borough",
    "link_name"
]

os.makedirs(REPORT_FOLDER, exist_ok=True)

# --------------------------------------------------
# Generate expected dates
# --------------------------------------------------

expected_dates = []

current_date = START_DATE

while current_date <= END_DATE:
    expected_dates.append(current_date)
    current_date += timedelta(days=1)

print(f"Expected number of daily files: {len(expected_dates)}")
print()

# --------------------------------------------------
# Audit each daily file
# --------------------------------------------------

daily_results = []

for expected_date in expected_dates:

    filename = f"traffic_{expected_date}.csv"
    filepath = os.path.join(RAW_FOLDER, filename)

    print(f"Checking {filename}...")

    # ----------------------------------------------
    # Check whether file exists
    # ----------------------------------------------

    if not os.path.exists(filepath):

        print("  MISSING FILE")

        daily_results.append({
            "date": expected_date,
            "file_exists": False
        })

        continue

    # ----------------------------------------------
    # Read CSV
    # ----------------------------------------------

    try:
        df = pd.read_csv(filepath, low_memory=False)

    except Exception as e:

        print(f"  ERROR READING FILE: {e}")

        daily_results.append({
            "date": expected_date,
            "file_exists": True,
            "read_error": str(e)
        })

        continue

    row_count = len(df)

    # ----------------------------------------------
    # Check columns
    # ----------------------------------------------

    missing_columns = [
        column
        for column in EXPECTED_COLUMNS
        if column not in df.columns
    ]

    # ----------------------------------------------
    # Missing values
    # ----------------------------------------------

    missing_counts = {}

    for column in EXPECTED_COLUMNS:

        if column in df.columns:
            missing_counts[column] = df[column].isna().sum()
        else:
            missing_counts[column] = None

    # ----------------------------------------------
    # Duplicate complete rows
    # ----------------------------------------------

    duplicate_rows = df.duplicated().sum()

    # ----------------------------------------------
    # Parse data_as_of
    # ----------------------------------------------

    invalid_dates = None
    wrong_date_rows = None
    min_timestamp = None
    max_timestamp = None

    if "data_as_of" in df.columns:

        timestamps = pd.to_datetime(
            df["data_as_of"],
            errors="coerce"
        )

        invalid_dates = timestamps.isna().sum()

        valid_timestamps = timestamps.dropna()

        if not valid_timestamps.empty:

            min_timestamp = valid_timestamps.min()
            max_timestamp = valid_timestamps.max()

            wrong_date_rows = (
                valid_timestamps.dt.date != expected_date
            ).sum()

        else:
            wrong_date_rows = 0

    # ----------------------------------------------
    # Convert speed and travel time to numeric
    # ----------------------------------------------

    speed = None
    travel_time = None

    if "speed" in df.columns:

        speed = pd.to_numeric(
            df["speed"],
            errors="coerce"
        )

    if "travel_time" in df.columns:

        travel_time = pd.to_numeric(
            df["travel_time"],
            errors="coerce"
        )

    # ----------------------------------------------
    # Speed statistics
    # ----------------------------------------------

    if speed is not None:

        speed_min = speed.min()
        speed_max = speed.max()
        speed_mean = speed.mean()

        speed_zero = (speed == 0).sum()
        speed_negative = (speed < 0).sum()

        speed_non_numeric = (
            speed.isna().sum()
            - df["speed"].isna().sum()
        )

    else:

        speed_min = None
        speed_max = None
        speed_mean = None
        speed_zero = None
        speed_negative = None
        speed_non_numeric = None

    # ----------------------------------------------
    # Travel-time statistics
    # ----------------------------------------------

    if travel_time is not None:

        travel_time_min = travel_time.min()
        travel_time_max = travel_time.max()
        travel_time_mean = travel_time.mean()

        travel_time_zero = (travel_time == 0).sum()
        travel_time_negative = (travel_time < 0).sum()

        travel_time_non_numeric = (
            travel_time.isna().sum()
            - df["travel_time"].isna().sum()
        )

    else:

        travel_time_min = None
        travel_time_max = None
        travel_time_mean = None
        travel_time_zero = None
        travel_time_negative = None
        travel_time_non_numeric = None

    # ----------------------------------------------
    # Unique link IDs
    # ----------------------------------------------

    if "link_id" in df.columns:
        unique_links = df["link_id"].nunique()
    else:
        unique_links = None

    # ----------------------------------------------
    # Store results
    # ----------------------------------------------

    result = {
        "date": expected_date,
        "file_exists": True,
        "row_count": row_count,

        "missing_columns": ",".join(missing_columns),

        "duplicate_rows": duplicate_rows,

        "invalid_data_as_of": invalid_dates,
        "wrong_date_rows": wrong_date_rows,
        "min_timestamp": min_timestamp,
        "max_timestamp": max_timestamp,

        "unique_link_ids": unique_links,

        "speed_min": speed_min,
        "speed_max": speed_max,
        "speed_mean": speed_mean,
        "speed_zero_count": speed_zero,
        "speed_negative_count": speed_negative,
        "speed_non_numeric_count": speed_non_numeric,

        "travel_time_min": travel_time_min,
        "travel_time_max": travel_time_max,
        "travel_time_mean": travel_time_mean,
        "travel_time_zero_count": travel_time_zero,
        "travel_time_negative_count": travel_time_negative,
        "travel_time_non_numeric_count": travel_time_non_numeric
    }

    # Add missing-value counts for each field
    for column in EXPECTED_COLUMNS:

        result[f"missing_{column}"] = missing_counts[column]

    daily_results.append(result)

    print(
        f"  Rows: {row_count:,} | "
        f"Duplicates: {duplicate_rows:,} | "
        f"Unique links: {unique_links}"
    )

# --------------------------------------------------
# Create audit report
# --------------------------------------------------

report = pd.DataFrame(daily_results)

report_file = os.path.join(
    REPORT_FOLDER,
    "traffic_daily_audit.csv"
)

report.to_csv(
    report_file,
    index=False
)

# --------------------------------------------------
# Overall summary
# --------------------------------------------------

print()
print("=" * 60)
print("AUDIT COMPLETE")
print("=" * 60)

existing_files = report["file_exists"].sum()

print(f"Expected files: {len(expected_dates)}")
print(f"Files found: {existing_files}")
print(f"Missing files: {len(expected_dates) - existing_files}")

if "row_count" in report.columns:

    total_rows = report["row_count"].sum()

    print(f"Total observations: {total_rows:,.0f}")

    valid_rows = report.dropna(subset=["row_count"])

    if not valid_rows.empty:

        smallest_day = valid_rows.loc[
            valid_rows["row_count"].idxmin()
        ]

        largest_day = valid_rows.loc[
            valid_rows["row_count"].idxmax()
        ]

        print()
        print(
            f"Smallest day: {smallest_day['date']} "
            f"({smallest_day['row_count']:,.0f} rows)"
        )

        print(
            f"Largest day: {largest_day['date']} "
            f"({largest_day['row_count']:,.0f} rows)"
        )

print()
print(f"Full audit saved to: {report_file}")