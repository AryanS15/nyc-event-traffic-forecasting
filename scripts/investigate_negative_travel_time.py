import pandas as pd
import glob
import os

RAW_FOLDER = "raw_data"
REPORT_FOLDER = "audit_reports"

os.makedirs(REPORT_FOLDER, exist_ok=True)

files = sorted(
    glob.glob(os.path.join(RAW_FOLDER, "traffic_*.csv"))
)

negative_rows = []

for i, filepath in enumerate(files, start=1):

    df = pd.read_csv(filepath, low_memory=False)

    df["travel_time"] = pd.to_numeric(
        df["travel_time"],
        errors="coerce"
    )

    df["speed"] = pd.to_numeric(
        df["speed"],
        errors="coerce"
    )

    # Find negative travel times
    negatives = df[df["travel_time"] < 0].copy()

    if len(negatives) > 0:

        print(
            f"{os.path.basename(filepath)}: "
            f"{len(negatives)} negative records"
        )

        negative_rows.append(negatives)

# --------------------------------------------------
# Combine all negative observations
# --------------------------------------------------

negative_df = pd.concat(
    negative_rows,
    ignore_index=True
)

negative_df = negative_df.sort_values(
    "data_as_of"
)

# Save all 110 records
output_path = os.path.join(
    REPORT_FOLDER,
    "negative_travel_times.csv"
)

negative_df.to_csv(
    output_path,
    index=False
)

# --------------------------------------------------
# Summary
# --------------------------------------------------

print()
print("=" * 70)
print("NEGATIVE TRAVEL TIME INVESTIGATION")
print("=" * 70)

print(f"Total negative records: {len(negative_df):,}")

print(
    f"Minimum travel time: "
    f"{negative_df['travel_time'].min()}"
)

print(
    f"Maximum negative travel time: "
    f"{negative_df['travel_time'].max()}"
)

print(
    f"Unique affected links: "
    f"{negative_df['link_id'].nunique()}"
)

print(
    f"First occurrence: "
    f"{negative_df['data_as_of'].min()}"
)

print(
    f"Last occurrence: "
    f"{negative_df['data_as_of'].max()}"
)

print()
print("=" * 70)
print("NEGATIVE VALUES")
print("=" * 70)

print(
    negative_df["travel_time"]
    .value_counts()
    .sort_index()
    .to_string()
)

print()
print("=" * 70)
print("AFFECTED LINKS")
print("=" * 70)

link_summary = (
    negative_df
    .groupby(
        ["link_id", "link_name", "borough"],
        dropna=False
    )
    .agg(
        negative_records=("travel_time", "size"),
        min_travel_time=("travel_time", "min"),
        max_travel_time=("travel_time", "max"),
        min_speed=("speed", "min"),
        max_speed=("speed", "max")
    )
    .reset_index()
    .sort_values(
        "negative_records",
        ascending=False
    )
)

print(
    link_summary.to_string(index=False)
)

print()
print("=" * 70)
print("SAMPLE RECORDS")
print("=" * 70)

print(
    negative_df[
        [
            "data_as_of",
            "link_id",
            "link_name",
            "borough",
            "speed",
            "travel_time"
        ]
    ]
    .to_string(index=False)
)

print()
print(f"Full report saved to: {output_path}")