-- =====================================================================
-- Discount Leakage & Profit Margin Analysis
-- Step 2: Analysis queries (run after 01_setup_snowflake.sql)
-- =====================================================================
USE WAREHOUSE ANALYTICS_WH;
USE SCHEMA SUPERSTORE_DB.RETAIL;

-- Q1. Overall KPIs ------------------------------------------------------
SELECT ROUND(SUM(SALES), 0)                          AS total_sales,
       ROUND(SUM(PROFIT), 0)                         AS total_profit,
       ROUND(SUM(PROFIT) / SUM(SALES) * 100, 1)      AS margin_pct,
       ROUND(SUM(DISCOUNT_AMOUNT), 0)                AS revenue_given_as_discount,
       ROUND(SUM(DISCOUNT_AMOUNT) / SUM(LIST_PRICE_SALES) * 100, 1) AS effective_discount_pct,
       ROUND(AVG(IS_LOSS_LINE) * 100, 1)             AS pct_lines_loss_making
FROM V_ORDERS;

-- Q2. Margin by year (is profitability improving?) ----------------------
SELECT ORDER_YEAR,
       ROUND(SUM(SALES), 0)                          AS sales,
       ROUND(SUM(PROFIT), 0)                         AS profit,
       ROUND(SUM(PROFIT) / SUM(SALES) * 100, 1)      AS margin_pct,
       ROUND(AVG(DISCOUNT) * 100, 1)                 AS avg_discount_pct
FROM V_ORDERS
GROUP BY ORDER_YEAR
ORDER BY ORDER_YEAR;

-- Q3. Core finding: margin by discount band ------------------------------
-- Shows the discount level at which order lines stop making money.
SELECT DISCOUNT_BAND,
       COUNT(*)                                      AS order_lines,
       ROUND(SUM(SALES), 0)                          AS sales,
       ROUND(SUM(PROFIT), 0)                         AS profit,
       ROUND(SUM(PROFIT) / SUM(SALES) * 100, 1)      AS margin_pct,
       ROUND(AVG(IS_LOSS_LINE) * 100, 1)             AS pct_loss_lines
FROM V_ORDERS
GROUP BY DISCOUNT_BAND
ORDER BY DISCOUNT_BAND;

-- Q4. Margin by category and sub-category ---------------------------------
SELECT CATEGORY,
       SUB_CATEGORY,
       ROUND(SUM(SALES), 0)                          AS sales,
       ROUND(SUM(PROFIT), 0)                         AS profit,
       ROUND(SUM(PROFIT) / SUM(SALES) * 100, 1)      AS margin_pct,
       ROUND(AVG(DISCOUNT) * 100, 1)                 AS avg_discount_pct
FROM V_ORDERS
GROUP BY CATEGORY, SUB_CATEGORY
ORDER BY profit ASC;          -- worst first

-- Q5. Margin by region -----------------------------------------------------
SELECT REGION,
       ROUND(SUM(SALES), 0)                          AS sales,
       ROUND(SUM(PROFIT), 0)                         AS profit,
       ROUND(SUM(PROFIT) / SUM(SALES) * 100, 1)      AS margin_pct,
       ROUND(AVG(DISCOUNT) * 100, 1)                 AS avg_discount_pct
FROM V_ORDERS
GROUP BY REGION
ORDER BY margin_pct;

-- Q6. States with the deepest discounting and their margin ------------------
SELECT STATE,
       REGION,
       ROUND(SUM(SALES), 0)                          AS sales,
       ROUND(SUM(PROFIT), 0)                         AS profit,
       ROUND(SUM(PROFIT) / SUM(SALES) * 100, 1)      AS margin_pct,
       ROUND(AVG(DISCOUNT) * 100, 1)                 AS avg_discount_pct
FROM V_ORDERS
GROUP BY STATE, REGION
HAVING SUM(SALES) > 10000
ORDER BY profit ASC
LIMIT 10;

-- Q7. Price leakage: profit lost on order lines discounted above 20% --------
-- Compares actual profit on >20% discount lines with what they would have made
-- at the margin of lines discounted 0-20% in the SAME sub-category.
WITH benchmark AS (
    SELECT SUB_CATEGORY,
           SUM(PROFIT) / NULLIF(SUM(SALES), 0)        AS healthy_margin
    FROM V_ORDERS
    WHERE DISCOUNT <= 0.20
    GROUP BY SUB_CATEGORY
),
deep AS (
    SELECT SUB_CATEGORY,
           SUM(SALES)   AS sales,
           SUM(PROFIT)  AS actual_profit
    FROM V_ORDERS
    WHERE DISCOUNT > 0.20
    GROUP BY SUB_CATEGORY
)
SELECT d.SUB_CATEGORY,
       ROUND(d.sales, 0)                                         AS deep_discount_sales,
       ROUND(d.actual_profit, 0)                                 AS actual_profit,
       ROUND(d.sales * b.healthy_margin, 0)                      AS profit_at_healthy_margin,
       ROUND(d.sales * b.healthy_margin - d.actual_profit, 0)    AS profit_leakage
FROM deep d
JOIN benchmark b ON d.SUB_CATEGORY = b.SUB_CATEGORY
ORDER BY profit_leakage DESC;

-- Total leakage (one number for your resume)
WITH benchmark AS (
    SELECT SUB_CATEGORY, SUM(PROFIT) / NULLIF(SUM(SALES), 0) AS healthy_margin
    FROM V_ORDERS WHERE DISCOUNT <= 0.20 GROUP BY SUB_CATEGORY
)
SELECT ROUND(SUM(o.SALES * b.healthy_margin - o.PROFIT), 0)  AS total_profit_leakage,
       ROUND(SUM(o.SALES), 0)                                AS sales_affected
FROM V_ORDERS o
JOIN benchmark b ON o.SUB_CATEGORY = b.SUB_CATEGORY
WHERE o.DISCOUNT > 0.20;

-- Q8. Products that lose money (portfolio review list) ------------------------
SELECT PRODUCT_ID,
       PRODUCT_NAME,
       CATEGORY,
       SUB_CATEGORY,
       COUNT(*)                                      AS order_lines,
       ROUND(SUM(SALES), 0)                          AS sales,
       ROUND(SUM(PROFIT), 0)                         AS profit,
       ROUND(AVG(DISCOUNT) * 100, 1)                 AS avg_discount_pct
FROM V_ORDERS
GROUP BY PRODUCT_ID, PRODUCT_NAME, CATEGORY, SUB_CATEGORY
HAVING SUM(PROFIT) < 0
ORDER BY profit ASC
LIMIT 20;

-- How concentrated are the losses? (Pareto)
WITH product_profit AS (
    SELECT PRODUCT_ID, SUM(PROFIT) AS profit
    FROM V_ORDERS
    GROUP BY PRODUCT_ID
    HAVING SUM(PROFIT) < 0
),
ranked AS (
    SELECT PRODUCT_ID,
           profit,
           ROW_NUMBER() OVER (ORDER BY profit ASC)                        AS rnk,
           SUM(profit) OVER (ORDER BY profit ASC
                             ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS running_loss,
           SUM(profit) OVER ()                                            AS total_loss,
           COUNT(*)    OVER ()                                            AS loss_products
    FROM product_profit
)
SELECT MIN(rnk)                         AS products_needed_for_80pct_of_losses,
       MAX(loss_products)               AS total_loss_making_products,
       ROUND(MAX(total_loss), 0)        AS total_loss
FROM ranked
WHERE running_loss <= 0.8 * total_loss;   -- losses are negative, so <= means "past 80%"

-- Q9. Segment x Category margin matrix ---------------------------------------
SELECT SEGMENT,
       ROUND(SUM(IFF(CATEGORY = 'Furniture',       PROFIT, 0)) / NULLIF(SUM(IFF(CATEGORY = 'Furniture',       SALES, 0)), 0) * 100, 1) AS furniture_margin,
       ROUND(SUM(IFF(CATEGORY = 'Office Supplies', PROFIT, 0)) / NULLIF(SUM(IFF(CATEGORY = 'Office Supplies', SALES, 0)), 0) * 100, 1) AS office_margin,
       ROUND(SUM(IFF(CATEGORY = 'Technology',      PROFIT, 0)) / NULLIF(SUM(IFF(CATEGORY = 'Technology',      SALES, 0)), 0) * 100, 1) AS tech_margin
FROM V_ORDERS
GROUP BY SEGMENT
ORDER BY SEGMENT;

-- Q10. Scenario: what if discounts were capped at 20%? -------------------------
-- Simple model: lines above 20% are repriced to 20% discount, quantity unchanged
-- (no volume loss assumed -- state this assumption in your README).
-- New sales = list price x 0.8; cost is unchanged, so extra sales flow to profit.
SELECT ROUND(SUM(PROFIT), 0)                                                        AS current_profit,
       ROUND(SUM(IFF(DISCOUNT > 0.20,
                     PROFIT + (LIST_PRICE_SALES * 0.80 - SALES),
                     PROFIT)), 0)                                                   AS profit_with_20pct_cap,
       ROUND(SUM(IFF(DISCOUNT > 0.20, LIST_PRICE_SALES * 0.80 - SALES, 0)), 0)      AS uplift
FROM V_ORDERS;
