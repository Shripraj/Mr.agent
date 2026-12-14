"""Generates a messy sample dataset (for tests/demo only; never used by the app itself)."""
import numpy as np, pandas as pd

def make_sample(path, n=300, seed=7):
    r = np.random.RandomState(seed)
    dates = pd.date_range("2024-01-01", periods=n, freq="D").strftime("%Y-%m-%d")
    region = r.choice(["North", "South", "East", "West"], n)
    spend = r.uniform(500, 5000, n).round(2)
    units = (spend / 100 + r.normal(0, 5, n) + np.where(region == "North", 8, 0) + np.arange(n) * .02).round().clip(1)
    price = r.uniform(20, 60, n).round(2)
    revenue = (units * price + r.normal(0, 50, n)).round(2)
    df = pd.DataFrame({"order_date": dates, "region": region, "units": units, "price": price, "marketing_spend": spend,
                       "revenue": revenue, "satisfaction": r.uniform(1, 5, n).round(1)})
    df.loc[r.choice(n, 20, replace=False), "satisfaction"] = np.nan
    df.loc[r.choice(n, 5, replace=False), "units"] = np.nan
    df.loc[3, "revenue"] = 250000  # outlier
    df["region"] = df["region"].where(r.rand(n) > .1, " " + df["region"] + " ")
    df["price_text"] = ["$" + f"{p:,.2f}" for p in df["price"]]
    df = pd.concat([df, df.iloc[:6]], ignore_index=True)  # duplicates
    df.to_csv(path, index=False); return df
