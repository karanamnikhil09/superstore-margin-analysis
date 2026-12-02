# Discount Leakage & Profit Margin Analysis

**Tools:** SQL (Snowflake) · Python (Pandas, NumPy, Matplotlib) · Power BI · Excel
**Dataset:** [Sample Superstore](https://www.kaggle.com/search?q=sample+superstore) (Kaggle) — about 10,000 order lines from a US retailer, 2014–2017

## Business question

The company is growing sales, but are discounts giving away profit? This project answers four questions:

1. At what discount level do orders stop making money?
2. How much profit is lost to deep discounting (**price leakage**)?
3. Which products, sub-categories and regions drag margin down?
4. What would a discount cap be worth?

## Approach

| Step | What I did | Tool |
|---|---|---|
| 1. Load and check | Loaded the CSV into Snowflake; checked row counts, nulls and duplicates | Snowflake SQL |
| 2. Model | Built a view with discount bands, list price before discount, discount amount and a loss-line flag | Snowflake SQL |
| 3. Analyse | Margin by discount band, sub-category, region, state and segment; loss-product Pareto | SQL + Pandas |
| 4. Price leakage | Compared profit on lines discounted above 20% with the margin the same sub-category earns at 20% or less | SQL + Pandas |
| 5. Scenario | Modelled the profit impact of capping discounts at 20% | SQL + Pandas |
| 6. Report | Two-page Power BI dashboard, plus an automated Excel report and charts from one Python script | Power BI, Python |

## Key findings

**Overall:** $2.30M sales, $286K profit, **12.5% margin**. About $567K of list-price revenue was given away as discounts, and **18.7% of order lines lose money**.

### 1. Margin turns negative once discounts go above 20%

![Margin by discount band](output/charts/01_margin_by_discount_band.png)

| Discount band | Order lines | Sales | Profit | Margin | Lines losing money |
|---|---:|---:|---:|---:|---:|
| No discount | 4,798 | $1,087,908 | $320,988 | 29.5% | 0% |
| 1–10% | 94 | $54,369 | $9,029 | 16.6% | 4% |
| 11–20% | 3,709 | $792,153 | $91,756 | 11.6% | 14% |
| 21–30% | 227 | $103,227 | -$10,369 | -10.0% | 92% |
| Above 30% | 1,166 | $259,543 | -$125,007 | -48.2% | 98% |

Lines discounted 0–20% earn a **21.8% margin**. Lines above 20% earn **-37.3%**: they bring in $363K of sales but lose $135K.

### 2. Price leakage of $209K

Compared with the margin each sub-category earns at a 20% discount or less, deep discounting cost **$209,350 in profit**. **Binders ($53K), Machines ($52K) and Tables ($41K)** account for 70% of it.

![Profit leakage](output/charts/04_profit_leakage.png)

### 3. Losses are concentrated

- **Tables** (-$17.7K, avg discount 26%), **Bookcases** (-$3.5K) and **Supplies** (-$1.2K) are the only loss-making sub-categories.
- **301 of 1,862 products** lose money (-$76.7K in total), but just **67 products cause 80% of that loss**. The worst are 3D printers and laser printers sold at 40–53% discounts.
- **Furniture** earns under 4% margin in every customer segment (1.8–3.3%), while Office Supplies and Technology earn 15–21%.

![Discount vs margin](output/charts/03_discount_vs_margin.png)

### 4. Central region discounts the most and earns the least

| Region | Margin | Avg discount |
|---|---:|---:|
| Central | 7.9% | 24% |
| South | 11.9% | 15% |
| East | 13.5% | 15% |
| West | 14.9% | 11% |

**Texas** (avg discount 37%, -$25.7K profit), **Ohio**, **Pennsylvania** and **Illinois** lose the most money, with about half their order lines unprofitable.

### 5. Scenario: cap discounts at 20%

Repricing the 1,393 order lines above 20% down to a 20% discount would add up to **$219K profit**, lifting margin from **12.5% to 20.1%** (assuming no customers buy less).

## Recommendations

1. **Cap standard discounts at 20%** and require approval above that. Nearly every line above 20% loses money.
2. **Review pricing on Tables and on high-discount Machines and Binders**, which account for most of the leakage.
3. **Focus on the 67 products that cause 80% of losses**: reprice them, stop discounting them, or drop them.
4. **Audit discounting in Texas, Illinois, Ohio and Pennsylvania**, where average discounts are 33–39%.

## Assumptions and limits

- Cost is not in the data, so it is implied as `sales − profit`.
- The discount-cap scenario assumes quantities stay the same. In practice some customers would buy less, so the uplift is an upper bound.
- "Healthy margin" means the margin the same sub-category earns at a 20% discount or less.

## How to run

```bash
pip install -r requirements.txt
# download "Sample - Superstore.csv" from Kaggle into data/
python3 analysis.py "data/Sample - Superstore.csv"
```

Outputs go to `output/`: charts, `margin_analysis.xlsx`, `findings.md` and `superstore_clean.csv` (for Power BI).
For Snowflake, run `sql/01_setup_snowflake.sql` and then `sql/02_analysis_queries.sql`. For the dashboard, follow `powerbi/POWERBI_GUIDE.md`.

## Repository structure

```
├── analysis.py                  # full analysis, charts, Excel report
├── sql/
│   ├── 01_setup_snowflake.sql   # warehouse, table, load, quality checks, view
│   └── 02_analysis_queries.sql  # 10 analysis queries
├── powerbi/
│   ├── POWERBI_GUIDE.md         # DAX measures and page layout
│   └── superstore_margin.pbix   # (add after building)
├── images/                      # dashboard screenshots
└── output/                      # generated by analysis.py
```
