import pandas as pd
import glob
import os

RAW_FOLDER = "raw_data"
REPORT_FOLDER = "audit_reports"

os.makedirs(REPORT_FOLDER, exist_ok=True)

files = sorted(glob.glob(os.path.join(RAW_FOLDER, "traffic_*.csv")))

rows = []

for i, filepath in enumerate(files, start=1):

    df = pd.read_csv(
        filepath,
        usecols=[
            "data_as_of",
            "link_id",
            "link_name",
            "borough",
            "speed",
            "travel_time"
        ],
        low_memory=False
    )

    df["speed"] = pd.to_numeric(df["speed"], errors="coerce")
    df["travel_time"] = pd.to_numeric(df["travel_time"], errors="coerce")

    # Only observations where the calculation makes physical sense
    df = df[
        (df["speed"] > 0) &
        (df["travel_time"] > 0)
    ].copy()

    # miles = mph * hours
    df["implied_distance_miles"] = (
        df["speed"] * df["travel_time"] / 3600
    )

    rows.append(df)

    print(f"Processed {i}/{len(files)}")


all_df = pd.concat(rows, ignore_index=True)

print()
print("=" * 75)
print("SPEED / TRAVEL-TIME CONSISTENCY")
print("=" * 75)

# ---------------------------------------------------------
# Establish typical implied distance for each link
# ---------------------------------------------------------

link_summary = (
    all_df
    .groupby(
        ["link_id", "link_name", "borough"],
        dropna=False
    )
    .agg(
        observations=("implied_distance_miles", "size"),
        median_distance=("implied_distance_miles", "median"),
        min_distance=("implied_distance_miles", "min"),
        max_distance=("implied_distance_miles", "max")
    )
    .reset_index()
)

link_summary.to_csv(
    os.path.join(
        REPORT_FOLDER,
        "implied_distance_by_link.csv"
    ),
    index=False
)

print(f"Links analyzed: {len(link_summary):,}")
print(f"Positive observations analyzed: {len(all_df):,}")


# ---------------------------------------------------------
# Check HIGH SPEED observations
# ---------------------------------------------------------

high_speed = all_df[
    all_df["speed"] >= 80
].copy()

high_speed = high_speed.merge(
    link_summary[
        ["link_id", "median_distance"]
    ],
    on="link_id",
    how="left"
)

high_speed["difference_percent"] = (
    abs(
        high_speed["implied_distance_miles"]
        - high_speed["median_distance"]
    )
    / high_speed["median_distance"]
    * 100
)

print()
print("=" * 75)
print("HIGH SPEED CONSISTENCY (>= 80 mph)")
print("=" * 75)

print(f"Records: {len(high_speed):,}")

print(
    f"Median difference from link's typical distance: "
    f"{high_speed['difference_percent'].median():.4f}%"
)

print(
    f"95th percentile difference: "
    f"{high_speed['difference_percent'].quantile(0.95):.4f}%"
)

print()
print("20 highest-speed observations:")

print(
    high_speed[
        [
            "data_as_of",
            "link_id",
            "speed",
            "travel_time",
            "implied_distance_miles",
            "median_distance",
            "difference_percent"
        ]
    ]
    .sort_values("speed", ascending=False)
    .head(20)
    .to_string(index=False)
)


# ---------------------------------------------------------
# Check HIGH TRAVEL TIME observations
# ---------------------------------------------------------

high_travel = all_df[
    all_df["travel_time"] >= 3600
].copy()

high_travel = high_travel.merge(
    link_summary[
        ["link_id", "median_distance"]
    ],
    on="link_id",
    how="left"
)

high_travel["difference_percent"] = (
    abs(
        high_travel["implied_distance_miles"]
        - high_travel["median_distance"]
    )
    / high_travel["median_distance"]
    * 100
)

print()
print("=" * 75)
print("HIGH TRAVEL-TIME CONSISTENCY (>= 3600 sec)")
print("=" * 75)

print(f"Records with positive speed: {len(high_travel):,}")

print(
    f"Median difference from link's typical distance: "
    f"{high_travel['difference_percent'].median():.4f}%"
)

print(
    f"95th percentile difference: "
    f"{high_travel['difference_percent'].quantile(0.95):.4f}%"
)

print()
print("20 highest travel-time observations:")

print(
    high_travel[
        [
            "data_as_of",
            "link_id",
            "speed",
            "travel_time",
            "implied_distance_miles",
            "median_distance",
            "difference_percent"
        ]
    ]
    .sort_values("travel_time", ascending=False)
    .head(20)
    .to_string(index=False)
)


# ---------------------------------------------------------
# Save extreme-observation consistency reports
# ---------------------------------------------------------

high_speed.to_csv(
    os.path.join(
        REPORT_FOLDER,
        "high_speed_consistency.csv"
    ),
    index=False
)

high_travel.to_csv(
    os.path.join(
        REPORT_FOLDER,
        "high_travel_time_consistency.csv"
    ),
    index=False
)

print()
print("Reports saved.")