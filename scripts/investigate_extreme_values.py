import pandas as pd
import glob
import os

RAW_FOLDER = "raw_data"
REPORT_FOLDER = "audit_reports"

os.makedirs(REPORT_FOLDER, exist_ok=True)

files = sorted(
    glob.glob(os.path.join(RAW_FOLDER, "traffic_*.csv"))
)

high_speed_rows = []
high_travel_rows = []

for i, filepath in enumerate(files, start=1):

    df = pd.read_csv(filepath, low_memory=False)

    df["speed"] = pd.to_numeric(
        df["speed"], errors="coerce"
    )

    df["travel_time"] = pd.to_numeric(
        df["travel_time"], errors="coerce"
    )

    # Investigation thresholds only
    high_speed = df[df["speed"] >= 80].copy()

    high_travel = df[
        df["travel_time"] >= 3600
    ].copy()

    if len(high_speed) > 0:
        high_speed_rows.append(high_speed)

    if len(high_travel) > 0:
        high_travel_rows.append(high_travel)

    print(f"Processed {i}/{len(files)}")

# --------------------------------------------------
# Combine results
# --------------------------------------------------

high_speed_df = pd.concat(
    high_speed_rows,
    ignore_index=True
)

high_travel_df = pd.concat(
    high_travel_rows,
    ignore_index=True
)

# --------------------------------------------------
# Save reports
# --------------------------------------------------

high_speed_df.to_csv(
    os.path.join(
        REPORT_FOLDER,
        "high_speed_records.csv"
    ),
    index=False
)

high_travel_df.to_csv(
    os.path.join(
        REPORT_FOLDER,
        "high_travel_time_records.csv"
    ),
    index=False
)

# --------------------------------------------------
# HIGH SPEED SUMMARY
# --------------------------------------------------

print()
print("=" * 70)
print("HIGH SPEED INVESTIGATION (>= 80 mph)")
print("=" * 70)

print(
    f"Number of records: "
    f"{len(high_speed_df):,}"
)

print(
    f"Unique links: "
    f"{high_speed_df['link_id'].nunique()}"
)

print(
    f"Minimum: "
    f"{high_speed_df['speed'].min()}"
)

print(
    f"Maximum: "
    f"{high_speed_df['speed'].max()}"
)

print()
print("Top affected links:")

speed_links = (
    high_speed_df
    .groupby(
        ["link_id", "link_name", "borough"],
        dropna=False
    )
    .agg(
        records=("speed", "size"),
        min_speed=("speed", "min"),
        max_speed=("speed", "max"),
        min_travel_time=("travel_time", "min"),
        max_travel_time=("travel_time", "max")
    )
    .reset_index()
    .sort_values("records", ascending=False)
)

print(
    speed_links.head(20).to_string(index=False)
)

print()
print("Highest 20 speed observations:")

print(
    high_speed_df[
        [
            "data_as_of",
            "link_id",
            "link_name",
            "borough",
            "speed",
            "travel_time"
        ]
    ]
    .sort_values("speed", ascending=False)
    .head(20)
    .to_string(index=False)
)

# --------------------------------------------------
# HIGH TRAVEL TIME SUMMARY
# --------------------------------------------------

print()
print("=" * 70)
print("HIGH TRAVEL TIME INVESTIGATION (>= 3600 seconds)")
print("=" * 70)

print(
    f"Number of records: "
    f"{len(high_travel_df):,}"
)

print(
    f"Unique links: "
    f"{high_travel_df['link_id'].nunique()}"
)

print(
    f"Minimum: "
    f"{high_travel_df['travel_time'].min()}"
)

print(
    f"Maximum: "
    f"{high_travel_df['travel_time'].max()}"
)

print()
print("Top affected links:")

travel_links = (
    high_travel_df
    .groupby(
        ["link_id", "link_name", "borough"],
        dropna=False
    )
    .agg(
        records=("travel_time", "size"),
        min_travel_time=("travel_time", "min"),
        max_travel_time=("travel_time", "max"),
        min_speed=("speed", "min"),
        max_speed=("speed", "max")
    )
    .reset_index()
    .sort_values("records", ascending=False)
)

print(
    travel_links.head(20).to_string(index=False)
)

print()
print("Highest 20 travel-time observations:")

print(
    high_travel_df[
        [
            "data_as_of",
            "link_id",
            "link_name",
            "borough",
            "speed",
            "travel_time"
        ]
    ]
    .sort_values(
        "travel_time",
        ascending=False
    )
    .head(20)
    .to_string(index=False)
)

print()
print("Reports saved:")
print("audit_reports/high_speed_records.csv")
print("audit_reports/high_travel_time_records.csv")