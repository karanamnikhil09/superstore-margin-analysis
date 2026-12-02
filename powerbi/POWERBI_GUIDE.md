# Power BI build guide

Build a two-page report: **Margin Overview** and **Discount Leakage**. It takes about 2–3 hours.

## 1. Load the data

Choose one option:

- **Option A (Snowflake, better for your resume):** Home → Get data → Snowflake. Server: `<your-account>.snowflakecomputing.com`, Warehouse: `ANALYTICS_WH`. Pick `SUPERSTORE_DB.RETAIL.V_ORDERS` and click **Load**.
- **Option B (CSV):** Home → Get data → Text/CSV, then pick `output/superstore_clean.csv` (created by `analysis.py`).

The DAX below uses the lowercase column names from the CSV. If you load from Snowflake, the columns arrive in uppercase (`SALES`, `PROFIT`…). Either rename those columns to lowercase in Power Query (double-click each header) or change the names in the DAX.

In Power Query, check that the date columns are typed as **Date**, `sales` / `profit` / `discount` as **Decimal number**, and `discount_band` as **Text**.

**Sorting the discount bands:** if you used the CSV, the bands may appear in the wrong order. Add a sort column in Power Query (Add Column → Conditional Column: No discount = 1, 1-10% = 2, 11-20% = 3, 21-30% = 4, Above 30% = 5). Then select `discount_band` → Column tools → **Sort by column** → your new column. The Snowflake view already numbers the bands, so it sorts correctly.

**Date table:** Modeling → New table:

```DAX
Calendar = ADDCOLUMNS(
    CALENDAR(MIN(Orders[order_date]), MAX(Orders[order_date])),
    "Year", YEAR([Date]),
    "Month", FORMAT([Date], "MMM"),
    "MonthNo", MONTH([Date]),
    "YearMonth", FORMAT([Date], "YYYY-MM")
)
```

Connect `Calendar[Date]` to `Orders[order_date]` in Model view, then mark it as a date table (Table tools → Mark as date table). Rename the main table to `Orders` first, or change the table name in the DAX below.

## 2. Measures

Create a blank table called `_Measures` (Home → Enter data → OK) and add these measures:

```DAX
Total Sales   = SUM(Orders[sales])
Total Profit  = SUM(Orders[profit])
Profit Margin % = DIVIDE([Total Profit], [Total Sales])

List Price Sales = SUM(Orders[list_price_sales])
Discount Given   = SUM(Orders[discount_amount])
Effective Discount % = DIVIDE([Discount Given], [List Price Sales])

Order Lines       = COUNTROWS(Orders)
Loss Lines        = CALCULATE([Order Lines], Orders[profit] < 0)
Loss Lines %      = DIVIDE([Loss Lines], [Order Lines])

Deep Discount Sales  = CALCULATE([Total Sales],  Orders[discount] > 0.2)
Deep Discount Profit = CALCULATE([Total Profit], Orders[discount] > 0.2)

-- Margin each sub-category earns when the discount is 20% or less
Healthy Margin % =
    CALCULATE([Profit Margin %], Orders[discount] <= 0.2)

-- Profit lost on deep-discount lines vs the healthy margin, summed per sub-category
Profit Leakage =
    SUMX(
        VALUES(Orders[sub_category]),
        CALCULATE([Deep Discount Sales]) * CALCULATE([Healthy Margin %])
            - CALCULATE([Deep Discount Profit])
    )

-- Scenario: profit if discounts above 20% were capped at 20%
Cap Uplift =
    SUMX(
        FILTER(Orders, Orders[discount] > 0.2),
        Orders[list_price_sales] * 0.8 - Orders[sales]
    )
Profit With 20% Cap = [Total Profit] + [Cap Uplift]

Profit YoY % =
    VAR prev = CALCULATE([Total Profit], SAMEPERIODLASTYEAR(Calendar[Date]))
    RETURN DIVIDE([Total Profit] - prev, prev)
```

Format the measures: currency for sales, profit and leakage, and percentage with 1 decimal for the % measures.

## 3. Page 1: Margin Overview

| Position | Visual | Fields |
|---|---|---|
| Top row | 4 **Cards** | Total Sales, Total Profit, Profit Margin %, Effective Discount % |
| Left middle | **Line and clustered column** | X: Calendar[YearMonth]; columns: Total Sales; line: Profit Margin % |
| Right middle | **Bar chart** | Y: sub_category; X: Total Profit (sorted ascending so losses show first) |
| Bottom left | **Filled map** or bar | state, Profit Margin % |
| Bottom right | **Matrix** | Rows: segment; Columns: category; Values: Profit Margin % |
| Side | **Slicers** | Calendar[Year], region, category |

Turn on conditional formatting for the matrix and the bar chart (Format → Data colors → fx → rules: red below 0, blue at 0 or above).

## 4. Page 2: Discount Leakage

| Position | Visual | Fields |
|---|---|---|
| Top row | 3 **Cards** | Profit Leakage, Loss Lines %, Cap Uplift |
| Left | **Column chart** | X: discount_band; Y: Profit Margin % (the main finding) |
| Right | **Scatter chart** | Details: sub_category; X: average of discount; Y: Profit Margin %; Size: Total Sales |
| Bottom left | **Bar chart** | sub_category by Profit Leakage (descending) |
| Bottom right | **Table** | product_name, Total Sales, Total Profit, average discount, filtered to Total Profit < 0, Top N = 15 by Total Profit (lowest) |

Add a **text box** at the top of page 2 with your 2–3 recommendations, written in plain business language. Example (replace with your own numbers): *"Capping discounts at 20% would recover about $X of profit. Review pricing on Tables and Bookcases, which lose money at current discount levels."*

## 5. Finish and publish

- Use one consistent colour theme (View → Themes) and the same fonts throughout.
- Give every visual a clear title, for example "Profit margin by discount band" rather than "Sum of profit by band".
- Save as `powerbi/superstore_margin.pbix`.
- Export each page as an image (File → Export → PDF, then screenshot, or use Windows Snipping Tool). Put the images in `images/` for the README.
- Optional: publish to the Power BI Service with a free work/student account. Don't use *Publish to web* if your organisation blocks it; screenshots are enough for GitHub.
