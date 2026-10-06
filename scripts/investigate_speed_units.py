import pandas as pd
import glob

files = sorted(glob.glob("raw_data/traffic_*.csv"))

speeds = []

for i, filepath in enumerate(files, start=1):

    df = pd.read_csv(
        filepath,
        usecols=["speed"],
        low_memory=False
    )

    df["speed"] = pd.to_numeric(
        df["speed"],
        errors="coerce"
    )

    # Positive speeds only
    speeds.append(
        df.loc[df["speed"] > 0, "speed"]
    )

    print(f"Processed {i}/{len(files)}")


speeds = pd.concat(speeds, ignore_index=True)

# ---------------------------------------------------------
# Convert reported mph back to km/h
# ---------------------------------------------------------

kmh = speeds * 1.609344

nearest_integer = kmh.round()

difference = abs(kmh - nearest_integer)


print()
print("=" * 70)
print("SPEED UNIT / QUANTIZATION INVESTIGATION")
print("=" * 70)

print(f"Positive speed observations: {len(speeds):,}")

print()
print("Distance from nearest integer after converting to km/h:")
print(f"Median: {difference.median():.6f}")
print(f"Mean:   {difference.mean():.6f}")
print(f"95th percentile: {difference.quantile(0.95):.6f}")
print(f"Maximum: {difference.max():.6f}")


# ---------------------------------------------------------
# Percentage extremely close to integer km/h
# ---------------------------------------------------------

for tolerance in [0.01, 0.02, 0.05, 0.10]:

    pct = (difference <= tolerance).mean() * 100

    print(
        f"Within {tolerance:.2f} km/h "
        f"of an integer: {pct:.2f}%"
    )


# ---------------------------------------------------------
# Examine unique reported speeds
# ---------------------------------------------------------

print()
print("=" * 70)
print("MOST COMMON SPEED VALUES")
print("=" * 70)

counts = speeds.value_counts().head(30)

for mph, count in counts.items():

    converted = mph * 1.609344

    print(
        f"{mph:7.2f} mph -> "
        f"{converted:8.3f} km/h -> "
        f"nearest integer {round(converted):3d} "
        f"| observations: {count:,}"
    )


# ---------------------------------------------------------
# Examine high speeds
# ---------------------------------------------------------

print()
print("=" * 70)
print("HIGH SPEED VALUES")
print("=" * 70)

high = speeds[speeds >= 80]

high_counts = (
    high.value_counts()
    .sort_index(ascending=False)
)

for mph, count in high_counts.head(30).items():

    converted = mph * 1.609344

    print(
        f"{mph:7.2f} mph -> "
        f"{converted:8.3f} km/h -> "
        f"nearest integer {round(converted):3d} "
        f"| observations: {count:,}"
    )