"""Finance revenue mapping. Method: one record that passes everything, then change one thing per scenario."""
from engine import Case

NAMES = {"ORD":"RAW_SALES.ORDERS_HEADER","ITM":"RAW_SALES.ORDER_LINE_ITEMS","CUST":"CRM_DB.CUSTOMER_MASTER",
         "PROD":"MDM.PRODUCT_CATALOG","FX":"FINANCE.DAILY_EXCHANGE_RATES","RET":"RAW_SALES.RETURNS_AGG"}
SCHEMA = {
 "ORD":"ORDER_ID VARCHAR, CUSTOMER_ID VARCHAR, ORDER_DATE TIMESTAMP, ORDER_STATUS VARCHAR, ORDER_TOTAL DOUBLE, CURRENCY_CODE VARCHAR, SOURCE_SYSTEM VARCHAR, DEVICE_TYPE VARCHAR, PROMO_CODE VARCHAR",
 "ITM":"ORDER_ID VARCHAR, LINE_ITEM_ID INTEGER, SKU_ID VARCHAR, UNIT_PRICE DOUBLE, QUANTITY INTEGER, DISCOUNT_AMT DOUBLE, IS_GIFT_CARD VARCHAR, SHIP_DATE DATE, DELIVERY_DATE DATE, UPDATED_AT TIMESTAMP",
 "CUST":"CUST_ID VARCHAR, LOYALTY_TIER VARCHAR, ACCOUNT_TYPE VARCHAR, EFF_START_DT DATE, EFF_END_DT DATE",
 "PROD":"SKU_ID VARCHAR, IS_CURRENT_FLAG VARCHAR, CATEGORY_CODE VARCHAR, PROD_TYPE VARCHAR, UNIT_COST DOUBLE",
 "FX":"FROM_CURR VARCHAR, TO_CURR VARCHAR, RATE_DATE DATE, RATE_TYPE VARCHAR, EXCHANGE_RATE DOUBLE",
 "RET":"ORIG_LINE_ITEM_ID INTEGER, RETURN_STATUS VARCHAR, REFUND_AMT DOUBLE"}

def build(run_date=None):
    c = Case(SCHEMA); n = [0]
    def s(sid, desc, expected, o={}, i={}, cu={}, p={}, fx=None, ret=(), dup=False):
        n[0] += 1; k = n[0]
        order = dict(ORDER_ID=f"ord{k:03}", CUSTOMER_ID=f"C{k:03}", ORDER_DATE="2025-03-10 10:00:00", ORDER_STATUS="COMPLETE",
                     ORDER_TOTAL=200.0, CURRENCY_CODE="USD", SOURCE_SYSTEM="WEB", DEVICE_TYPE="DESKTOP", PROMO_CODE=None) | o
        item = dict(ORDER_ID=order["ORDER_ID"], LINE_ITEM_ID=k, SKU_ID=f"SKU{k:03}", UNIT_PRICE=100.0, QUANTITY=2, DISCOUNT_AMT=10.0,
                    IS_GIFT_CARD="N", SHIP_DATE="2025-03-11", DELIVERY_DATE="2025-03-13", UPDATED_AT="2025-03-13 09:00:00") | i
        c.add("ORD", **order); c.add("ITM", **item)
        if dup:  # older copy of the same line, must be removed by de-duplication
            c.add("ITM", **(item | dict(UNIT_PRICE=999.0, UPDATED_AT="2025-03-12 09:00:00")))
        if cu is not None:
            c.add("CUST", **(dict(CUST_ID=order["CUSTOMER_ID"], LOYALTY_TIER="GOLD", ACCOUNT_TYPE="RETAIL", EFF_START_DT="2024-01-01", EFF_END_DT="9999-12-31") | cu))
        if p is not None:
            c.add("PROD", **(dict(SKU_ID=item["SKU_ID"], IS_CURRENT_FLAG="Y", CATEGORY_CODE="ELEC", PROD_TYPE="PHYSICAL", UNIT_COST=50.0) | p))
        if fx:
            row = [fx[0], "USD", order["ORDER_DATE"][:10], "SPOT_CLOSE", fx[1]]
            if row not in c.rows["FX"]: c.rows["FX"].append(row)
        for status, amt in ret:
            c.add("RET", ORIG_LINE_ITEM_ID=k, RETURN_STATUS=status, REFUND_AMT=amt)
        c.scen.append((sid, k, desc, expected))
        return k

    s("F01", "Base: passes every join and filter", dict(GROSS_ITEM_AMT_USD=200.0, NET_REVENUE_USD=190.0, GROSS_MARGIN_PCT=47.37, CUSTOMER_TIER_HIST="GOLD", CHANNEL_GROUPING="WEB_DIRECT", REVENUE_RECOG_DATE="2025-03-13", OUTCOME="LOAD"))
    for st in ("CANCELLED", "TEST", "FRAUD"):
        s(f"F-{st}", f"Order status {st}", dict(dropped_at="ORD filter"), o=dict(ORDER_STATUS=st))
    s("F02", "Order date on the 2024-01-01 boundary", dict(OUTCOME="LOAD"), o=dict(ORDER_DATE="2024-01-01 00:00:00"))
    s("F03", "Order one second before 2024", dict(dropped_at="ORD filter"), o=dict(ORDER_DATE="2023-12-31 23:59:59"))
    s("F04", "Gift card line", dict(dropped_at="ITM join"), i=dict(IS_GIFT_CARD="Y"))
    s("F05", "Zero quantity line", dict(dropped_at="ITM join"), i=dict(QUANTITY=0))
    s("F06", "Internal employee", dict(dropped_at="CUST filter"), cu=dict(ACCOUNT_TYPE="INTERNAL_EMPLOYEE"))
    s("F07", "No customer record, order total exactly 1000", dict(CUSTOMER_TIER_HIST="VIP_GUEST"), o=dict(ORDER_TOTAL=1000.0), cu=None)
    s("F08", "No customer record, order total 999.99", dict(CUSTOMER_TIER_HIST="STANDARD"), o=dict(ORDER_TOTAL=999.99), cu=None)
    s("F09", "Customer history ended before order (SCD2)", dict(CUSTOMER_TIER_HIST="STANDARD"), cu=dict(EFF_END_DT="2025-01-01"))
    s("F10", "No product record", dict(OUTCOME="LOAD", CHANNEL_GROUPING="WEB_DIRECT"), p=None)
    s("F11", "EUR order with rate 1.10", dict(GROSS_ITEM_AMT_USD=220.0, NET_REVENUE_USD=209.0), o=dict(CURRENCY_CODE="EUR"), fx=("EUR", 1.10))
    s("F12", "DQ-01: non-USD with no exchange rate", dict(OUTCOME="ERR_MISSING_FX"), o=dict(CURRENCY_CODE="JPY"))
    s("F13", "Approved partial refund", dict(NET_REVENUE_USD=140.0), ret=[("APPROVED", 50.0)])
    s("F14", "Rejected refund is ignored", dict(NET_REVENUE_USD=190.0), ret=[("REJECTED", 50.0)])
    s("F15", "Two approved refunds must not duplicate the line", dict(NET_REVENUE_USD=140.0), ret=[("APPROVED", 20.0), ("APPROVED", 30.0)])
    s("F16", "DQ-02: refund exceeds purchase", dict(NET_REVENUE_USD=-60.0, GROSS_MARGIN_PCT=0.0, AUDIT_FLAG="NEG_REV_REVIEW"), ret=[("APPROVED", 250.0)])
    s("F17", "DQ-03: margin below -50%", dict(GROSS_MARGIN_PCT=-57.89, PRICING_ANOMALY="Y"), p=dict(UNIT_COST=150.0))
    s("F18", "DQ-03: margin above 95%", dict(GROSS_MARGIN_PCT=97.89, PRICING_ANOMALY="Y"), p=dict(UNIT_COST=2.0))
    s("F19", "DQ-04: duplicate line, keep latest", dict(NET_REVENUE_USD=190.0), dup=True)
    s("F20", "Affiliate promo beats POS", dict(CHANNEL_GROUPING="AFFILIATE"), o=dict(PROMO_CODE="AFF_NEW", SOURCE_SYSTEM="POS"))
    s("F21", "POS order", dict(CHANNEL_GROUPING="BRICK_AND_MORTAR"), o=dict(SOURCE_SYSTEM="POS"))
    s("F22", "iOS order", dict(CHANNEL_GROUPING="MOBILE_APP"), o=dict(DEVICE_TYPE="IOS"))
    s("F23", "Digital product uses order date", dict(REVENUE_RECOG_DATE="2025-03-10"), i=dict(SHIP_DATE=None, DELIVERY_DATE=None), p=dict(PROD_TYPE="DIGITAL"))
    s("F24", "Shipped, not delivered: ship date + 3", dict(REVENUE_RECOG_DATE="2025-03-14"), i=dict(DELIVERY_DATE=None))
    s("F25", "Unshipped physical item is held", dict(OUTCOME="HOLD_UNSHIPPED"), i=dict(SHIP_DATE=None, DELIVERY_DATE=None))
    k = s("F26", "Repeat buyer, first order", dict(CUST_ORDER_SEQ=1, IS_REPEAT_BUYER_FLG="N"), o=dict(CUSTOMER_ID="CREP"), cu=dict(CUST_ID="CREP"))
    s("F27", "Repeat buyer, second order", dict(CUST_ORDER_SEQ=2, IS_REPEAT_BUYER_FLG="Y"), o=dict(CUSTOMER_ID="CREP", ORDER_DATE="2025-04-10 10:00:00"), cu=None)
    return c

# Left-join conditions are kept in ON (see Open_Questions #1)
JOINS = """FROM ORD
 JOIN ITM ON ORD.ORDER_ID=ITM.ORDER_ID AND ITM.IS_GIFT_CARD='N' AND ITM.QUANTITY>0
 LEFT JOIN CUST ON ORD.CUSTOMER_ID=CUST.CUST_ID AND ORD.ORDER_DATE BETWEEN CUST.EFF_START_DT AND CUST.EFF_END_DT
 LEFT JOIN PROD ON ITM.SKU_ID=PROD.SKU_ID AND PROD.IS_CURRENT_FLAG='Y' AND PROD.CATEGORY_CODE IS NOT NULL
 LEFT JOIN FX ON ORD.CURRENCY_CODE=FX.FROM_CURR AND CAST(ORD.ORDER_DATE AS DATE)=FX.RATE_DATE AND FX.TO_CURR='USD' AND FX.RATE_TYPE='SPOT_CLOSE'
 LEFT JOIN (SELECT ORIG_LINE_ITEM_ID, SUM(REFUND_AMT) REFUND_AMT FROM RET WHERE RETURN_STATUS='APPROVED' GROUP BY 1) RET ON ITM.LINE_ITEM_ID=RET.ORIG_LINE_ITEM_ID"""
ORD_F = "ORD.ORDER_STATUS NOT IN ('CANCELLED','TEST','FRAUD') AND ORD.ORDER_DATE>='2024-01-01'"
CUST_F = "COALESCE(CUST.ACCOUNT_TYPE,'') <> 'INTERNAL_EMPLOYEE'"

SQL = f"""
WITH j AS (
 SELECT ITM.LINE_ITEM_ID SK, UPPER(TRIM(ORD.ORDER_ID))||'-'||LPAD(CAST(ITM.LINE_ITEM_ID AS VARCHAR),4,'0') ORDER_LINE_NK,
  ORD.*, ITM.UNIT_PRICE, ITM.QUANTITY, ITM.DISCOUNT_AMT, ITM.SHIP_DATE, ITM.DELIVERY_DATE, ITM.UPDATED_AT,
  CUST.LOYALTY_TIER, PROD.PROD_TYPE, PROD.UNIT_COST, RET.REFUND_AMT,
  CASE WHEN ORD.CURRENCY_CODE='USD' THEN 1.0 ELSE FX.EXCHANGE_RATE END RATE
 {JOINS} WHERE {ORD_F} AND {CUST_F}
 QUALIFY ROW_NUMBER() OVER (PARTITION BY ORDER_LINE_NK ORDER BY ITM.UPDATED_AT DESC)=1),
a AS (
 SELECT *, UNIT_PRICE*QUANTITY*RATE GROSS_ITEM_AMT_USD,
  (UNIT_PRICE*QUANTITY-COALESCE(DISCOUNT_AMT,0)-COALESCE(REFUND_AMT,0))*RATE NET_REVENUE_USD,
  DENSE_RANK() OVER (PARTITION BY CUSTOMER_ID ORDER BY ORDER_DATE, ORDER_ID) CUST_ORDER_SEQ,
  CASE WHEN LOYALTY_TIER IS NULL AND ORDER_TOTAL>=1000 THEN 'VIP_GUEST' ELSE COALESCE(LOYALTY_TIER,'STANDARD') END CUSTOMER_TIER_HIST,
  CASE WHEN PROMO_CODE LIKE 'AFF_%' THEN 'AFFILIATE' WHEN SOURCE_SYSTEM='POS' THEN 'BRICK_AND_MORTAR'
       WHEN DEVICE_TYPE IN ('IOS','ANDROID') THEN 'MOBILE_APP' ELSE 'WEB_DIRECT' END CHANNEL_GROUPING,
  CASE WHEN PROD_TYPE='DIGITAL' THEN CAST(ORDER_DATE AS DATE) ELSE COALESCE(DELIVERY_DATE, CAST(SHIP_DATE + INTERVAL 3 DAY AS DATE)) END REVENUE_RECOG_DATE
 FROM j),
m AS (
 SELECT *, CASE WHEN NET_REVENUE_USD<=0 THEN 0.00 ELSE ROUND((NET_REVENUE_USD-UNIT_COST*QUANTITY*RATE)/NET_REVENUE_USD*100,2) END GROSS_MARGIN_PCT FROM a)
SELECT SK, ORDER_LINE_NK, CUSTOMER_TIER_HIST, GROSS_ITEM_AMT_USD, NET_REVENUE_USD, GROSS_MARGIN_PCT, CHANNEL_GROUPING,
 CUST_ORDER_SEQ, CASE WHEN CUST_ORDER_SEQ>1 THEN 'Y' ELSE 'N' END IS_REPEAT_BUYER_FLG, REVENUE_RECOG_DATE,
 CASE WHEN RATE IS NULL THEN 'ERR_MISSING_FX' WHEN REVENUE_RECOG_DATE IS NULL THEN 'HOLD_UNSHIPPED' ELSE 'LOAD' END OUTCOME,
 CASE WHEN NET_REVENUE_USD<0 THEN 'NEG_REV_REVIEW' END AUDIT_FLAG,
 CASE WHEN GROSS_MARGIN_PCT<-50 OR GROSS_MARGIN_PCT>95 THEN 'Y' ELSE 'N' END PRICING_ANOMALY
FROM m ORDER BY SK"""

K = "SELECT DISTINCT ITM.LINE_ITEM_ID "
FUNNEL = [("ORD filter", f"{K} FROM ORD JOIN ITM USING (ORDER_ID) WHERE {ORD_F}"),
          ("ITM join", f"{K} FROM ORD JOIN ITM ON ORD.ORDER_ID=ITM.ORDER_ID AND ITM.IS_GIFT_CARD='N' AND ITM.QUANTITY>0 WHERE {ORD_F}"),
          ("CUST filter", f"{K} {JOINS} WHERE {ORD_F} AND {CUST_F}")]

# Same query with the document's conditions applied in WHERE, to show the data loss
STRICT = f"SELECT COUNT(DISTINCT ITM.LINE_ITEM_ID) {JOINS} WHERE {ORD_F} AND CUST.ACCOUNT_TYPE<>'INTERNAL_EMPLOYEE' AND PROD.CATEGORY_CODE IS NOT NULL AND FX.RATE_TYPE='SPOT_CLOSE' AND RET.REFUND_AMT IS NOT NULL"

NOTES = [
 ("Left-join conditions (ACCOUNT_TYPE, CATEGORY_CODE, RATE_TYPE, RETURN_STATUS) are listed as 'WHERE / ON'. In WHERE they turn left joins into inner joins and drop USD orders, non-returned lines and guests.", "Applied in ON."),
 ("In ON, the ACCOUNT_TYPE condition would not exclude staff; they would just look like unknown customers.", "Staff are excluded in WHERE, unmatched customers are kept."),
 ("MAP-05 defaults NET_REVENUE_USD to 0, but DQ-01 quarantines rows with no exchange rate.", "Quarantine (ERR_MISSING_FX)."),
 ("LIKE 'AFF_%': the underscore is a wildcard, so 'AFFX1' also matches.", "Kept as written."),
 ("MAP-10 uses PROD.PROD_TYPE but PROD is not in its source aliases. With no product record the type is unknown.", "Treated as physical."),
 ("MAP-08 does not say whether cancelled or older orders count in the sequence.", "Only rows that pass the filters count."),
 ("MAP-06 has no rule for a missing UNIT_COST (no product record).", "Margin left empty."),
]
