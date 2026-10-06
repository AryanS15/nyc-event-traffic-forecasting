import pandas as pd
import glob

files = sorted(glob.glob("raw_data/traffic_*.csv"))

total_high = 0
positive_speed = 0
zero_speed = 0
negative_speed = 0
missing_speed = 0

zero_speed_rows = []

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
        df["speed"],
        errors="coerce"
    )

    df["travel_time"] = pd.to_numeric(
        df["travel_time"],
        errors="coerce"
    )

    # All high travel-time observations
    high = df[df["travel_time"] >= 3600].copy()

    total_high += len(high)

    positive_speed += (high["speed"] > 0).sum()
    zero_speed += (high["speed"] == 0).sum()
    negative_speed += (high["speed"] < 0).sum()
    missing_speed += high["speed"].isna().sum()

    # Save high-travel-time observations with zero speed
    zero_rows = high[high["speed"] == 0].copy()

    if len(zero_rows) > 0:
        zero_speed_rows.append(zero_rows)

    print(f"Processed {i}/{len(files)}")


print()
print("=" * 70)
print("HIGH TRAVEL-TIME COUNT CHECK")
print("=" * 70)

print(f"travel_time >= 3600: {total_high:,}")
print(f"  speed > 0:          {positive_speed:,}")
print(f"  speed = 0:          {zero_speed:,}")
print(f"  speed < 0:          {negative_speed:,}")
print(f"  speed missing:      {missing_speed:,}")

check = (
    positive_speed
    + zero_speed
    + negative_speed
    + missing_speed
)

print()
print(f"Category total:       {check:,}")
print(f"Matches total:        {check == total_high}")


# -------------------------------------------------------
# Examine zero-speed + high-travel-time observations
# -------------------------------------------------------

if zero_speed_rows:

    zero_df = pd.concat(
        zero_speed_rows,
        ignore_index=True
    )

    print()
    print("=" * 70)
    print("ZERO SPEED + HIGH TRAVEL TIME")
    print("=" * 70)

    print(f"Records: {len(zero_df):,}")

    print(
        f"Unique links: "
        f"{zero_df['link_id'].nunique()}"
    )

    print(
        f"Minimum travel time: "
        f"{zero_df['travel_time'].min()}"
    )

    print(
        f"Maximum travel time: "
        f"{zero_df['travel_time'].max()}"
    )

    print()
    print("Affected links:")

    link_summary = (
        zero_df
        .groupby(
            ["link_id", "link_name", "borough"],
            dropna=False
        )
        .agg(
            records=("travel_time", "size"),
            min_travel_time=("travel_time", "min"),
            max_travel_time=("travel_time", "max")
        )
        .reset_index()
        .sort_values(
            "records",
            ascending=False
        )
    )

    print(link_summary.to_string(index=False))

    print()
    print("Highest travel-time observations:")

    print(
        zero_df[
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
        .head(30)
        .to_string(index=False)
    )

    zero_df.to_csv(
        "audit_reports/high_travel_time_zero_speed.csv",
        index=False
    )

    print()
    print(
        "Saved: "
        "audit_reports/high_travel_time_zero_speed.csv"
    )