import pandas as pd
import glob

files = sorted(glob.glob("raw_data/traffic_*.csv"))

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

    df["speed"] = pd.to_numeric(
        df["speed"], errors="coerce"
    )

    df["travel_time"] = pd.to_numeric(
        df["travel_time"], errors="coerce"
    )

    # Positive observations only
    df = df[
        (df["speed"] > 0) &
        (df["travel_time"] > 0)
    ].copy()

    # Calculate implied link distance
    df["implied_distance"] = (
        df["speed"] * df["travel_time"] / 3600
    )

    rows.append(df)

    print(f"Processed {i}/{len(files)}")


all_df = pd.concat(rows, ignore_index=True)

# -------------------------------------------------------
# Typical implied distance for each roadway link
# -------------------------------------------------------

link_medians = (
    all_df
    .groupby("link_id")["implied_distance"]
    .median()
    .rename("median_link_distance")
)

all_df = all_df.merge(
    link_medians,
    on="link_id",
    how="left"
)

# Percentage deviation from link's typical distance
all_df["difference_percent"] = (
    abs(
        all_df["implied_distance"]
        - all_df["median_link_distance"]
    )
    / all_df["median_link_distance"]
    * 100
)

# -------------------------------------------------------
# Convert published mph to inferred integer km/h
# -------------------------------------------------------

all_df["inferred_kmh"] = (
    all_df["speed"] * 1.609344
).round().astype(int)


# -------------------------------------------------------
# High travel-time observations only
# -------------------------------------------------------

high = all_df[
    all_df["travel_time"] >= 3600
].copy()


print()
print("=" * 75)
print("LOW-SPEED CONSISTENCY FOR HIGH TRAVEL TIMES")
print("=" * 75)

print(f"Observations: {len(high):,}")

# -------------------------------------------------------
# Group by inferred km/h
# -------------------------------------------------------

summary = (
    high
    .groupby("inferred_kmh")
    .agg(
        observations=("difference_percent", "size"),
        median_speed_mph=("speed", "median"),
        median_travel_time=("travel_time", "median"),
        median_error_pct=("difference_percent", "median"),
        error_95th_pct=("difference_percent",
                        lambda x: x.quantile(0.95))
    )
    .reset_index()
    .sort_values("inferred_kmh")
)

print()
print(summary.to_string(index=False))


# -------------------------------------------------------
# Overall comparison by low-speed ranges
# -------------------------------------------------------

high["speed_group"] = pd.cut(
    high["inferred_kmh"],
    bins=[0, 1, 2, 3, 5, 10, 20, 1000],
    labels=[
        "1 km/h",
        "2 km/h",
        "3 km/h",
        "4-5 km/h",
        "6-10 km/h",
        "11-20 km/h",
        ">20 km/h"
    ]
)

group_summary = (
    high
    .groupby(
        "speed_group",
        observed=True
    )
    .agg(
        observations=("difference_percent", "size"),
        median_error_pct=("difference_percent", "median"),
        error_95th_pct=("difference_percent",
                        lambda x: x.quantile(0.95))
    )
    .reset_index()
)

print()
print("=" * 75)
print("GROUPED LOW-SPEED COMPARISON")
print("=" * 75)

print(group_summary.to_string(index=False))


summary.to_csv(
    "audit_reports/high_travel_time_by_speed.csv",
    index=False
)