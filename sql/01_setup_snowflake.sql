-- =====================================================================
-- Discount Leakage & Profit Margin Analysis
-- Step 1: Snowflake setup and data load
-- Dataset: Sample - Superstore.csv (Kaggle)
-- =====================================================================
-- How to run: Snowflake web UI (Snowsight) -> Projects -> Worksheets -> + SQL Worksheet
-- Run each block in order.

-- 1. Warehouse, database, schema --------------------------------------
CREATE WAREHOUSE IF NOT EXISTS ANALYTICS_WH
  WAREHOUSE_SIZE = 'XSMALL'
  AUTO_SUSPEND = 60          -- suspends after 60s idle, saves free-trial credits
  AUTO_RESUME = TRUE;

CREATE DATABASE IF NOT EXISTS SUPERSTORE_DB;
CREATE SCHEMA IF NOT EXISTS SUPERSTORE_DB.RETAIL;

USE WAREHOUSE ANALYTICS_WH;
USE SCHEMA SUPERSTORE_DB.RETAIL;

-- 2. Raw orders table (one row per order line) --------------------------
CREATE OR REPLACE TABLE ORDERS (
    ROW_ID         INTEGER,
    ORDER_ID       VARCHAR(20),
    ORDER_DATE     DATE,
    SHIP_DATE      DATE,
    SHIP_MODE      VARCHAR(20),
    CUSTOMER_ID    VARCHAR(20),
    CUSTOMER_NAME  VARCHAR(100),
    SEGMENT        VARCHAR(20),
    COUNTRY        VARCHAR(50),
    CITY           VARCHAR(50),
    STATE          VARCHAR(50),
    POSTAL_CODE    VARCHAR(10),
    REGION         VARCHAR(20),
    PRODUCT_ID     VARCHAR(20),
    CATEGORY       VARCHAR(30),
    SUB_CATEGORY   VARCHAR(30),
    PRODUCT_NAME   VARCHAR(300),
    SALES          NUMBER(12,4),
    QUANTITY       INTEGER,
    DISCOUNT       NUMBER(5,2),
    PROFIT         NUMBER(12,4)
);

-- 3. Load the CSV --------------------------------------------------------
-- Easiest way: Snowsight -> Data -> Databases -> SUPERSTORE_DB -> RETAIL -> ORDERS
--   -> "Load Data" -> upload Sample - Superstore.csv
--   File format options: Header = skip first line, Field optionally enclosed by = double quote,
--   Date format = M/D/YYYY, Encoding = WINDOWS1252.
--
-- Or via SQL with a named stage (upload the file to the stage in Snowsight first):
CREATE OR REPLACE FILE FORMAT SUPERSTORE_CSV
  TYPE = CSV
  SKIP_HEADER = 1
  FIELD_OPTIONALLY_ENCLOSED_BY = '"'
  DATE_FORMAT = 'MM/DD/YYYY'
  ENCODING = 'WINDOWS1252';

CREATE OR REPLACE STAGE SUPERSTORE_STAGE FILE_FORMAT = SUPERSTORE_CSV;

-- After uploading the file to SUPERSTORE_STAGE in Snowsight:
COPY INTO ORDERS
  FROM @SUPERSTORE_STAGE
  FILE_FORMAT = (FORMAT_NAME = SUPERSTORE_CSV)
  ON_ERROR = 'ABORT_STATEMENT';

-- 4. Data quality checks (screenshot these for your README) -------------
SELECT COUNT(*)                          AS row_count,          -- expect 9,994
       COUNT(DISTINCT ORDER_ID)          AS orders,
       COUNT(DISTINCT CUSTOMER_ID)       AS customers,
       COUNT(DISTINCT PRODUCT_ID)        AS products,
       MIN(ORDER_DATE)                   AS first_order,
       MAX(ORDER_DATE)                   AS last_order
FROM ORDERS;

-- Nulls in key columns
SELECT SUM(IFF(SALES IS NULL, 1, 0))    AS null_sales,
       SUM(IFF(PROFIT IS NULL, 1, 0))   AS null_profit,
       SUM(IFF(DISCOUNT IS NULL, 1, 0)) AS null_discount
FROM ORDERS;

-- Duplicate order lines
SELECT ROW_ID, COUNT(*) AS n
FROM ORDERS
GROUP BY ROW_ID
HAVING COUNT(*) > 1;

-- 5. Analysis view: adds discount bands and derived columns --------------
CREATE OR REPLACE VIEW V_ORDERS AS
SELECT
    o.*,
    YEAR(ORDER_DATE)                              AS ORDER_YEAR,
    DATE_TRUNC('MONTH', ORDER_DATE)               AS ORDER_MONTH,
    CASE
        WHEN DISCOUNT = 0     THEN '1. No discount'
        WHEN DISCOUNT <= 0.10 THEN '2. 1-10%'
        WHEN DISCOUNT <= 0.20 THEN '3. 11-20%'
        WHEN DISCOUNT <= 0.30 THEN '4. 21-30%'
        ELSE                       '5. Above 30%'
    END                                           AS DISCOUNT_BAND,
    SALES / NULLIF(1 - DISCOUNT, 0)               AS LIST_PRICE_SALES,   -- sales before discount
    SALES / NULLIF(1 - DISCOUNT, 0) - SALES       AS DISCOUNT_AMOUNT,    -- revenue given away
    IFF(PROFIT < 0, 1, 0)                         AS IS_LOSS_LINE
FROM ORDERS o;
