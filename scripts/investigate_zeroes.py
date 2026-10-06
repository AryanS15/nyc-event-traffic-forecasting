import pandas as pd
import os
import glob

RAW_FOLDER = "raw_data"

# Counters
total_rows = 0

speed_zero = 0
travel_zero = 0

both_zero = 0
speed_zero_travel_nonzero = 0
speed_nonzero_travel_zero = 0
both_nonzero = 0

# Get all CSV files
files = glob.glob(os.path.join(RAW_FOLDER, "traffic_*.csv"))

print(f"Found {len(files)} files")

for i, filepath in enumerate(files, start=1):

    df = pd.read_csv(
        filepath,
        usecols=["speed", "travel_time"]
    )

    # Make sure both columns are numeric
    speed = pd.to_numeric(df["speed"], errors="coerce")
    travel = pd.to_numeric(df["travel_time"], errors="coerce")

    total_rows += len(df)

    # Conditions
    s0 = speed == 0
    t0 = travel == 0

    speed_zero += s0.sum()
    travel_zero += t0.sum()

    both_zero += (s0 & t0).sum()

    speed_zero_travel_nonzero += (
        s0 & ~t0
    ).sum()

    speed_nonzero_travel_zero += (
        ~s0 & t0
    ).sum()

    both_nonzero += (
        ~s0 & ~t0
    ).sum()

    print(f"Processed {i}/{len(files)} files")

# --------------------------------------------------
# Results
# --------------------------------------------------

print()
print("=" * 60)
print("ZERO VALUE INVESTIGATION")
print("=" * 60)

print(f"Total observations: {total_rows:,}")

print()
print(f"speed = 0: {speed_zero:,}")
print(f"travel_time = 0: {travel_zero:,}")

print()
print("Combinations:")
print(f"speed = 0 AND travel_time = 0: {both_zero:,}")

print(
    "speed = 0 AND travel_time != 0: "
    f"{speed_zero_travel_nonzero:,}"
)

print(
    "speed != 0 AND travel_time = 0: "
    f"{speed_nonzero_travel_zero:,}"
)

print(
    "speed != 0 AND travel_time != 0: "
    f"{both_nonzero:,}"
)

# --------------------------------------------------
# Percentages
# --------------------------------------------------

if speed_zero > 0:

    percentage = (
        both_zero / speed_zero
    ) * 100

    print()
    print(
        "Percentage of speed=0 observations "
        "that also have travel_time=0:"
    )

    print(f"{percentage:.4f}%")