"""
Discount Leakage & Profit Margin Analysis -- Superstore
=======================================================
Runs the full analysis in Python, mirroring sql/02_analysis_queries.sql.

Outputs (written to ./output):
  - charts/*.png              charts for the README and resume portfolio
  - margin_analysis.xlsx      one sheet per analysis, ready for review
  - superstore_clean.csv      cleaned data with derived columns, for Power BI
  - findings.md               key numbers, auto-written from the data

Usage:
  python analysis.py "data/Sample - Superstore.csv"
"""

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np
import pandas as pd

OUT = Path("output")
CHARTS = OUT / "charts"
DEEP_DISCOUNT = 0.20          # threshold for "deep" discounting
BAND_EDGES = [-0.001, 0, 0.10, 0.20, 0.30, 1.0]
BAND_LABELS = ["No discount", "1-10%", "11-20%", "21-30%", "Above 30%"]

# Chart styling
BLUE, RED, GREY = "#1F4E79", "#C0392B", "#7F8C8D"
plt.rcParams.update({
    "figure.dpi": 130, "axes.spines.top": False, "axes.spines.right": False,
    "axes.titleweight": "bold", "axes.titlesize": 12, "font.size": 10,
})


# ----------------------------------------------------------------------------
# 1. Load and clean
# ----------------------------------------------------------------------------
def load(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, encoding="windows-1252")
    df.columns = (df.columns.str.strip().str.lower()
                  .str.replace("-", "_").str.replace(" ", "_"))

    required = {"order_id", "order_date", "customer_id", "segment", "state", "region",
                "product_id", "category", "sub_category", "product_name",
                "sales", "quantity", "discount", "profit"}
    missing = required - set(df.columns)
    if missing:
        sys.exit(f"Missing columns in CSV: {sorted(missing)}")

    n_raw = len(df)
    df = df.drop_duplicates()
    try:                                   # Kaggle file uses M/D/YYYY, e.g. 11/8/2016
        df["order_date"] = pd.to_datetime(df["order_date"], format="%m/%d/%Y")
    except ValueError:
        df["order_date"] = pd.to_datetime(df["order_date"], format="mixed")
    df = df.dropna(subset=["sales", "profit", "discount"])

    # Derived columns
    df["order_year"] = df["order_date"].dt.year
    df["order_month"] = df["order_date"].dt.to_period("M").dt.to_timestamp()
    df["discount_band"] = pd.cut(df["discount"], BAND_EDGES, labels=BAND_LABELS)
    df["list_price_sales"] = df["sales"] / (1 - df["discount"])
    df["discount_amount"] = df["list_price_sales"] - df["sales"]
    df["margin_pct"] = df["profit"] / df["sales"]
    df["is_loss_line"] = (df["profit"] < 0).astype(int)

    print(f"Loaded {n_raw:,} rows -> {len(df):,} after cleaning "
          f"({df['order_date'].min():%b %Y} to {df['order_date'].max():%b %Y})")
    return df


def summarise(g: pd.core.groupby.DataFrameGroupBy) -> pd.DataFrame:
    """Standard sales / profit / margin / discount summary for any grouping."""
    out = g.agg(order_lines=("sales", "size"), sales=("sales", "sum"),
                profit=("profit", "sum"), avg_discount=("discount", "mean"),
                loss_lines=("is_loss_line", "mean"))
    out["margin_pct"] = out["profit"] / out["sales"]
    return out


# ----------------------------------------------------------------------------
# 2. Analyses
# ----------------------------------------------------------------------------
def run(df: pd.DataFrame) -> dict:
    r = {}

    # Overall KPIs
    r["kpi"] = pd.Series({
        "Total sales": df["sales"].sum(),
        "Total profit": df["profit"].sum(),
        "Profit margin": df["profit"].sum() / df["sales"].sum(),
        "Revenue given as discount": df["discount_amount"].sum(),
        "Effective discount rate": df["discount_amount"].sum() / df["list_price_sales"].sum(),
        "Loss-making order lines": df["is_loss_line"].mean(),
    })

    r["by_year"] = summarise(df.groupby("order_year"))
    r["by_band"] = summarise(df.groupby("discount_band", observed=True))
    r["by_subcat"] = summarise(df.groupby(["category", "sub_category"])).sort_values("profit")
    r["by_region"] = summarise(df.groupby("region")).sort_values("margin_pct")
    r["by_state"] = (summarise(df.groupby(["state", "region"]))
                     .query("sales > 10000").sort_values("profit").head(10))

    # Price leakage vs healthy margin in the same sub-category
    healthy = (df[df["discount"] <= DEEP_DISCOUNT].groupby("sub_category")
               .apply(lambda x: x["profit"].sum() / x["sales"].sum(), include_groups=False)
               .rename("healthy_margin"))
    deep = df[df["discount"] > DEEP_DISCOUNT].join(healthy, on="sub_category")
    deep["expected_profit"] = deep["sales"] * deep["healthy_margin"]
    leak = (deep.groupby("sub_category")
            .agg(deep_discount_sales=("sales", "sum"), actual_profit=("profit", "sum"),
                 profit_at_healthy_margin=("expected_profit", "sum")))
    leak["profit_leakage"] = leak["profit_at_healthy_margin"] - leak["actual_profit"]
    r["leakage"] = leak.sort_values("profit_leakage", ascending=False)

    # Loss-making products + Pareto concentration
    prod = (df.groupby("product_id")
            .agg(product_name=("product_name", "first"), category=("category", "first"),
                 sub_category=("sub_category", "first"),
                 order_lines=("sales", "size"), sales=("sales", "sum"),
                 profit=("profit", "sum"), avg_discount=("discount", "mean")))
    loss_prod = prod[prod["profit"] < 0].sort_values("profit")
    cum_share = loss_prod["profit"].cumsum() / loss_prod["profit"].sum()
    r["loss_products"] = loss_prod
    r["pareto"] = {
        "loss_products": len(loss_prod),
        "all_products": len(prod),
        "total_loss": loss_prod["profit"].sum(),
        "products_for_80pct": int((cum_share < 0.80).sum() + 1),
    }

    # Segment x category margin matrix
    seg = df.groupby(["segment", "category"])[["profit", "sales"]].sum()
    r["seg_cat"] = (seg["profit"] / seg["sales"]).unstack()

    # Scenario: cap discount at 20% (quantity and cost unchanged)
    capped = df["discount"] > DEEP_DISCOUNT
    uplift = (df.loc[capped, "list_price_sales"] * (1 - DEEP_DISCOUNT) - df.loc[capped, "sales"]).sum()
    r["scenario"] = {
        "current_profit": df["profit"].sum(),
        "uplift": uplift,
        "new_profit": df["profit"].sum() + uplift,
        "current_margin": df["profit"].sum() / df["sales"].sum(),
        "new_margin": (df["profit"].sum() + uplift) / (df["sales"].sum() + uplift),
        "lines_affected": int(capped.sum()),
    }
    return r


# ----------------------------------------------------------------------------
# 3. Charts
# ----------------------------------------------------------------------------
def money(x, _=None):
    sign = "-" if x < 0 else ""
    return f"{sign}${abs(x)/1000:,.0f}K" if abs(x) >= 1000 else f"{sign}${abs(x):,.0f}"


def charts(df: pd.DataFrame, r: dict) -> None:
    CHARTS.mkdir(parents=True, exist_ok=True)

    # 1. Margin by discount band -- the headline chart
    b = r["by_band"]
    fig, ax = plt.subplots(figsize=(7, 4))
    colors = [BLUE if m >= 0 else RED for m in b["margin_pct"]]
    bars = ax.bar(b.index.astype(str), b["margin_pct"], color=colors)
    ax.axhline(0, color="black", lw=0.8)
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(1.0))
    ax.bar_label(bars, labels=[f"{m:.0%}" for m in b["margin_pct"]], padding=3)
    lo, hi = b["margin_pct"].min(), b["margin_pct"].max()
    ax.set_ylim(min(lo * 1.2, 0), max(hi * 1.25, 0.05))
    ax.set_title("Profit margin by discount band")
    ax.set_xlabel("Discount band"); ax.set_ylabel("Profit margin")
    fig.tight_layout(); fig.savefig(CHARTS / "01_margin_by_discount_band.png"); plt.close(fig)

    # 2. Profit by sub-category
    s = r["by_subcat"].reset_index().sort_values("profit")
    fig, ax = plt.subplots(figsize=(7, 5.5))
    ax.barh(s["sub_category"], s["profit"], color=[RED if p < 0 else BLUE for p in s["profit"]])
    ax.axvline(0, color="black", lw=0.8)
    ax.xaxis.set_major_formatter(mtick.FuncFormatter(money))
    ax.set_title("Profit by sub-category")
    ax.set_xlabel("Profit")
    fig.tight_layout(); fig.savefig(CHARTS / "02_profit_by_subcategory.png"); plt.close(fig)

    # 3. Discount vs margin by sub-category (bubble = sales)
    fig, ax = plt.subplots(figsize=(7, 5))
    ax.scatter(s["avg_discount"], s["margin_pct"], s=s["sales"] / s["sales"].max() * 900,
               color=[RED if m < 0 else BLUE for m in s["margin_pct"]], alpha=0.6, edgecolor="white")
    for _, row in s.iterrows():
        ax.annotate(row["sub_category"], (row["avg_discount"], row["margin_pct"]),
                    fontsize=8, xytext=(4, 4), textcoords="offset points", color=GREY)
    ax.axhline(0, color="black", lw=0.8)
    ax.xaxis.set_major_formatter(mtick.PercentFormatter(1.0))
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(1.0))
    ax.set_title("Average discount vs profit margin by sub-category (bubble = sales)")
    ax.set_xlabel("Average discount"); ax.set_ylabel("Profit margin")
    fig.tight_layout(); fig.savefig(CHARTS / "03_discount_vs_margin.png"); plt.close(fig)

    # 4. Profit leakage by sub-category
    lk = r["leakage"].query("profit_leakage > 0").sort_values("profit_leakage")
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.barh(lk.index, lk["profit_leakage"], color=RED)
    ax.xaxis.set_major_formatter(mtick.FuncFormatter(money))
    ax.set_title(f"Profit leakage from discounts above {DEEP_DISCOUNT:.0%}")
    ax.set_xlabel("Profit lost vs. healthy margin in same sub-category")
    fig.tight_layout(); fig.savefig(CHARTS / "04_profit_leakage.png"); plt.close(fig)

    # 5. Region margin
    rg = r["by_region"]
    fig, ax = plt.subplots(figsize=(6, 3.5))
    bars = ax.bar(rg.index, rg["margin_pct"], color=BLUE)
    ax.bar_label(bars, labels=[f"{m:.1%}\n(avg disc {d:.0%})" for m, d in
                               zip(rg["margin_pct"], rg["avg_discount"])], padding=3, fontsize=8)
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(1.0))
    ax.set_ylim(0, rg["margin_pct"].max() * 1.35)
    ax.set_title("Profit margin by region")
    fig.tight_layout(); fig.savefig(CHARTS / "05_margin_by_region.png"); plt.close(fig)

    # 6. Monthly sales and profit trend
    m = df.groupby("order_month")[["sales", "profit"]].sum()
    fig, ax = plt.subplots(figsize=(8, 3.5))
    ax.plot(m.index, m["sales"], color=BLUE, label="Sales")
    ax.plot(m.index, m["profit"], color=RED, label="Profit")
    ax.yaxis.set_major_formatter(mtick.FuncFormatter(money))
    ax.legend(frameon=False); ax.set_title("Monthly sales and profit")
    fig.tight_layout(); fig.savefig(CHARTS / "06_monthly_trend.png"); plt.close(fig)


# ----------------------------------------------------------------------------
# 4. Excel report, Power BI file, findings
# ----------------------------------------------------------------------------
def excel(r: dict) -> None:
    with pd.ExcelWriter(OUT / "margin_analysis.xlsx", engine="openpyxl") as xw:
        r["kpi"].rename("value").to_frame().to_excel(xw, sheet_name="KPIs")
        r["by_year"].to_excel(xw, sheet_name="By year")
        r["by_band"].to_excel(xw, sheet_name="By discount band")
        r["by_subcat"].to_excel(xw, sheet_name="By sub-category")
        r["by_region"].to_excel(xw, sheet_name="By region")
        r["by_state"].to_excel(xw, sheet_name="Worst states")
        r["leakage"].to_excel(xw, sheet_name="Profit leakage")
        r["loss_products"].head(50).to_excel(xw, sheet_name="Loss products (top 50)")
        r["seg_cat"].to_excel(xw, sheet_name="Segment x category")
        pd.Series(r["scenario"]).rename("value").to_frame().to_excel(xw, sheet_name="Scenario 20% cap")
        for ws in xw.book.worksheets:
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = 22


def findings(r: dict) -> str:
    def d(x):
        return f"-${abs(x):,.0f}" if x < 0 else f"${x:,.0f}"

    k, b, p, sc = r["kpi"], r["by_band"], r["pareto"], r["scenario"]
    deep = b.loc[["21-30%", "Above 30%"]] if "21-30%" in b.index else b.iloc[-2:]
    deep_margin = deep["profit"].sum() / deep["sales"].sum()
    low = b.loc[["No discount", "1-10%", "11-20%"]] if "No discount" in b.index else b.iloc[:3]
    low_margin = low["profit"].sum() / low["sales"].sum()
    worst = r["by_subcat"].head(3).reset_index()
    total_leak = r["leakage"]["profit_leakage"].clip(lower=0).sum()

    lines = [
        "# Key findings (auto-generated from the data)", "",
        "## Headline numbers",
        f"- Total sales **{d(k['Total sales'])}**, profit **{d(k['Total profit'])}**, "
        f"margin **{k['Profit margin']:.1%}**",
        f"- **{d(k['Revenue given as discount'])}** of list-price revenue given away as discounts "
        f"(effective discount rate {k['Effective discount rate']:.1%})",
        f"- **{k['Loss-making order lines']:.1%}** of order lines lose money", "",
        "## 1. Margin by discount level",
        f"- Lines discounted 0-20% earn a **{low_margin:.1%}** margin; lines above 20% earn **{deep_margin:.1%}**",
        f"- Lines above 20% discount generate **{d(deep['sales'].sum())}** in sales but "
        f"**{d(deep['profit'].sum())}** in profit", "",
        "## 2. Price leakage",
        f"- Compared with the margin each sub-category earns at <=20% discount, deep discounting cost "
        f"**{d(total_leak)}** in profit",
        f"- Biggest leaks: " + ", ".join(f"{i} ({d(v)})" for i, v in
                                         r["leakage"]["profit_leakage"].head(3).items()), "",
        "## 3. Loss-making sub-categories and products",
        "- Worst sub-categories by profit: " + ", ".join(
            f"{row.sub_category} ({d(row.profit)}, avg discount {row.avg_discount:.0%})"
            for row in worst.itertuples()),
        f"- **{p['loss_products']:,}** of {p['all_products']:,} products lose money in total "
        f"({d(p['total_loss'])}); just **{p['products_for_80pct']}** of them account for 80% of the loss", "",
        "## 4. Scenario: cap discounts at 20%",
        f"- Repricing the {sc['lines_affected']:,} order lines above 20% to a 20% discount would add "
        f"**{d(sc['uplift'])}** profit (margin {sc['current_margin']:.1%} -> {sc['new_margin']:.1%})",
        "- Assumes quantities stay the same; in reality some volume would be lost, so treat this as an upper bound", "",
        "## Regions",
    ] + [f"- {reg}: margin {row.margin_pct:.1%}, avg discount {row.avg_discount:.0%}"
         for reg, row in r["by_region"].iterrows()]
    return "\n".join(lines) + "\n"


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit('Usage: python analysis.py "data/Sample - Superstore.csv"')
    OUT.mkdir(exist_ok=True)
    df = load(sys.argv[1])
    r = run(df)
    charts(df, r)
    excel(r)
    df.to_csv(OUT / "superstore_clean.csv", index=False)
    text = findings(r)
    (OUT / "findings.md").write_text(text, encoding="utf-8")
    print("\n" + text)
    print(f"Done. Charts, Excel report and Power BI file written to ./{OUT}/")


if __name__ == "__main__":
    main()
