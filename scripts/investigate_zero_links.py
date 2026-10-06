import pandas as pd
import os
import glob
from collections import defaultdict

RAW_FOLDER = "raw_data"
REPORT_FOLDER = "audit_reports"

os.makedirs(REPORT_FOLDER, exist_ok=True)

files = sorted(
    glob.glob(os.path.join(RAW_FOLDER, "traffic_*.csv"))
)

print(f"Found {len(files)} files")
print()

# --------------------------------------------------
# Overall per-link statistics
# --------------------------------------------------

link_total = defaultdict(int)
link_zero_zero = defaultdict(int)

link_name = {}
link_borough = {}

# Store one row per link per day
daily_link_results = []

# --------------------------------------------------
# Process each daily file
# --------------------------------------------------

for i, filepath in enumerate(files, start=1):

    filename = os.path.basename(filepath)

    # traffic_2025-10-01.csv -> 2025-10-01
    date_string = (
        filename
        .replace("traffic_", "")
        .replace(".csv", "")
    )

    print(
        f"Processing {i}/{len(files)}: "
        f"{date_string}"
    )

    df = pd.read_csv(
        filepath,
        usecols=[
            "speed",
            "travel_time",
            "link_id",
            "link_name",
            "borough"
        ],
        low_memory=False
    )

    # Convert numeric columns
    df["speed"] = pd.to_numeric(
        df["speed"],
        errors="coerce"
    )

    df["travel_time"] = pd.to_numeric(
        df["travel_time"],
        errors="coerce"
    )

    # Identify 0/0 observations
    df["zero_zero"] = (
        (df["speed"] == 0)
        &
        (df["travel_time"] == 0)
    )

    # ----------------------------------------------
    # Overall link statistics
    # ----------------------------------------------

    grouped = df.groupby("link_id")

    for lid, group in grouped:

        total = len(group)
        zero_count = group["zero_zero"].sum()

        link_total[lid] += total
        link_zero_zero[lid] += zero_count

        # Save descriptive fields
        if lid not in link_name:

            link_name[lid] = (
                group["link_name"]
                .dropna()
                .iloc[0]
                if group["link_name"].notna().any()
                else None
            )

            link_borough[lid] = (
                group["borough"]
                .dropna()
                .iloc[0]
                if group["borough"].notna().any()
                else None
            )

        # Was EVERY observation for this link
        # on this day 0/0?
        all_zero_today = (
            zero_count == total
            and total > 0
        )

        daily_link_results.append({
            "date": date_string,
            "link_id": lid,
            "total_observations": total,
            "zero_zero_observations": zero_count,
            "all_zero_zero_day": all_zero_today
        })

# --------------------------------------------------
# Build overall per-link report
# --------------------------------------------------

link_rows = []

for lid in link_total:

    total = link_total[lid]
    zeros = link_zero_zero[lid]

    zero_percentage = (
        zeros / total * 100
        if total > 0
        else 0
    )

    link_rows.append({
        "link_id": lid,
        "link_name": link_name.get(lid),
        "borough": link_borough.get(lid),
        "total_observations": total,
        "zero_zero_observations": zeros,
        "zero_zero_percentage": zero_percentage
    })

link_report = pd.DataFrame(link_rows)

# Highest raw number of 0/0 observations
link_report = link_report.sort_values(
    "zero_zero_observations",
    ascending=False
)

link_report.to_csv(
    os.path.join(
        REPORT_FOLDER,
        "zero_by_link.csv"
    ),
    index=False
)

# --------------------------------------------------
# Daily link report
# --------------------------------------------------

daily_report = pd.DataFrame(
    daily_link_results
)

daily_report["date"] = pd.to_datetime(
    daily_report["date"]
)

daily_report.to_csv(
    os.path.join(
        REPORT_FOLDER,
        "zero_by_link_daily.csv"
    ),
    index=False
)

# --------------------------------------------------
# Calculate longest consecutive run of
# completely 0/0 days for each link
# --------------------------------------------------

streak_results = []

for lid, group in daily_report.groupby("link_id"):

    group = group.sort_values("date")

    zero_days = group[
        group["all_zero_zero_day"]
    ]["date"].tolist()

    longest_streak = 0
    current_streak = 0

    streak_start = None
    longest_start = None
    longest_end = None

    previous_date = None

    for current_date in zero_days:

        if (
            previous_date is not None
            and
            (current_date - previous_date).days == 1
        ):

            current_streak += 1

        else:

            current_streak = 1
            streak_start = current_date

        if current_streak > longest_streak:

            longest_streak = current_streak
            longest_start = streak_start
            longest_end = current_date

        previous_date = current_date

    streak_results.append({
        "link_id": lid,
        "link_name": link_name.get(lid),
        "borough": link_borough.get(lid),

        "total_observations":
            link_total[lid],

        "zero_zero_observations":
            link_zero_zero[lid],

        "zero_zero_percentage":
            (
                link_zero_zero[lid]
                / link_total[lid]
                * 100
            ),

        "longest_all_zero_streak_days":
            longest_streak,

        "streak_start":
            longest_start,

        "streak_end":
            longest_end
    })

streak_report = pd.DataFrame(
    streak_results
)

streak_report = streak_report.sort_values(
    [
        "longest_all_zero_streak_days",
        "zero_zero_percentage"
    ],
    ascending=False
)

streak_report.to_csv(
    os.path.join(
        REPORT_FOLDER,
        "zero_link_streaks.csv"
    ),
    index=False
)

# --------------------------------------------------
# Print useful summaries
# --------------------------------------------------

print()
print("=" * 70)
print("TOP LINKS BY NUMBER OF 0/0 OBSERVATIONS")
print("=" * 70)

print(
    link_report[
        [
            "link_id",
            "link_name",
            "borough",
            "total_observations",
            "zero_zero_observations",
            "zero_zero_percentage"
        ]
    ]
    .head(20)
    .to_string(index=False)
)

print()
print("=" * 70)
print("LONGEST CONSECUTIVE ALL-0/0 DAILY STREAKS")
print("=" * 70)

print(
    streak_report[
        [
            "link_id",
            "link_name",
            "borough",
            "zero_zero_percentage",
            "longest_all_zero_streak_days",
            "streak_start",
            "streak_end"
        ]
    ]
    .head(20)
    .to_string(index=False)
)

print()
print("Reports saved:")
print(
    "audit_reports/zero_by_link.csv"
)
print(
    "audit_reports/zero_by_link_daily.csv"
)
print(
    "audit_reports/zero_link_streaks.csv"
)