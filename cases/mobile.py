"""Weekly mobile plan eligibility mapping."""
from datetime import date, timedelta
from engine import Case

NAMES = {"SP":"SRC.SUBSCRIBER_PROFILE","RM":"SRC.REGION_MASTER","WU":"SRC.WEEKLY_USAGE_AGG","PC":"SRC.PLAN_CATALOG_WEEKLY",
         "CR":"SRC.CHURN_RISK_SCORE","DND":"SRC.DND_OPT_OUT"}
SCHEMA = {
 "SP":"MSISDN VARCHAR, CIRCLE_CODE VARCHAR, ACTIVATION_DATE DATE, ACCOUNT_STATUS VARCHAR, KYC_VERIFIED_FLAG VARCHAR, CONNECTION_TYPE VARCHAR",
 "RM":"CIRCLE_CODE VARCHAR, CIRCLE_NAME VARCHAR, REGION_TIER VARCHAR",
 "WU":"MSISDN VARCHAR, WEEK_ID VARCHAR, TOTAL_BYTES_7D BIGINT",
 "PC":"PLAN_ID VARCHAR, TARGET_TIER VARCHAR, EFFECTIVE_WEEK VARCHAR, IS_PROMO_ACTIVE INTEGER, START_DT DATE, END_DT DATE, PRIORITY_RANK INTEGER, MRP_PRICE DOUBLE, BASE_DISC_PCT DOUBLE",
 "CR":"MSISDN VARCHAR, SCORE_DATE DATE, RISK_SCORE DOUBLE",
 "DND":"MSISDN VARCHAR"}
PLANS = [("WK_WINBACK_FREE_1GB",1,49.0),("WK_UNLIM_5G_PRO",2,499.0),("WK_VALUE_COMBO_299",3,299.0),
         ("WK_STARTER_DATA_PACK",4,149.0),("WK_VOICE_SAVER_99",5,99.0),("BASE_STD_PLAN",99,199.0)]

def build(run_date):
    c = Case(SCHEMA); c.today = run_date
    y, w, _ = run_date.isocalendar(); c.week = f"{y}-W{w:02}"
    d = lambda days: (run_date + timedelta(days)).isoformat()
    def circle(code, tier, plans=True, week=None, active=1, end=6):
        c.add("RM", CIRCLE_CODE=code, CIRCLE_NAME=f" {code.lower()} circle ", REGION_TIER=tier)
        if plans:
            for pid, rank, mrp in PLANS:
                c.add("PC", PLAN_ID=pid, TARGET_TIER=tier, EFFECTIVE_WEEK=week or c.week, IS_PROMO_ACTIVE=active,
                      START_DT=d(-6), END_DT=d(end), PRIORITY_RANK=rank, MRP_PRICE=mrp, BASE_DISC_PCT=10.0)
    for code, tier in (("METRO","TIER_1_METRO"),("URBAN","TIER_2_URBAN"),("RURAL","TIER_3_RURAL")): circle(code, tier)
    circle("NOPLAN", "X_NOPLAN", plans=False)
    circle("OLDWEEK", "X_OLDWEEK", week="2000-W01")
    circle("INACTIVE", "X_INACTIVE", active=0)
    circle("EXPIRED", "X_EXPIRED", end=-1)

    n = [0]
    def s(sid, desc, expected, circ="METRO", age=800, gb=2.5, risk=0.10, sp={}, dnd=False):
        n[0] += 1; k = n[0]
        msisdn = f"9190000{k:05}"
        c.add("SP", **(dict(MSISDN=msisdn, CIRCLE_CODE=circ, ACTIVATION_DATE=d(-age), ACCOUNT_STATUS="ACTIVE",
                            KYC_VERIFIED_FLAG="Y", CONNECTION_TYPE="PREPAID") | sp))
        if gb is not None: c.add("WU", MSISDN=msisdn, WEEK_ID=c.week, TOTAL_BYTES_7D=int(round(gb*7*1073741824)))
        if risk is not None: c.add("CR", MSISDN=msisdn, SCORE_DATE=d(-1), RISK_SCORE=risk)
        if dnd: c.add("DND", MSISDN=msisdn)
        c.scen.append((sid, k, desc, expected))
    P = "OFFERED_PLAN_CODE"; D = "DISCOUNT_PCT"; F = "FINAL_OFFER_PRICE"
    s("M01", "R01: metro, loyal, heavy user, churn exactly 0.75", {P:"WK_UNLIM_5G_PRO", D:25.0, F:374.25}, risk=0.75)
    s("M02", "R01 usage boundary 2.00 GB, high churn", {P:"WK_UNLIM_5G_PRO", D:25.0}, gb=2.00, risk=0.90)
    s("M03", "Just under R01: 1.99 GB", {P:"BASE_STD_PLAN", D:25.0}, gb=1.99, risk=0.90)
    s("M04", "R02: new metro user under 1 GB", {P:"WK_STARTER_DATA_PACK", D:10.0, F:134.10}, age=89, gb=0.99)
    s("M05", "R03: urban, mid tenure, churn 0.50", {P:"WK_VALUE_COMBO_299", D:15.0, F:254.15}, circ="URBAN", age=90, gb=1.00, risk=0.50)
    s("M06", "R03 missed: churn 0.49", {P:"BASE_STD_PLAN", D:10.0}, circ="URBAN", age=365, gb=1.50, risk=0.49)
    s("M07", "Tenure 366 days becomes LOYAL", {"TENURE_BUCKET":"LOYAL"}, age=366)
    s("M08", "R04: rural, 0.49 GB", {P:"WK_VOICE_SAVER_99", D:10.0, F:89.10}, circ="RURAL", gb=0.49)
    s("M09", "R05: silent user, churn 0.80", {P:"WK_WINBACK_FREE_1GB", D:100.0, F:0.0}, gb=0.0, risk=0.80)
    s("M10", "No usage row and no churn score", {"AVG_DAILY_DATA_GB":0.0, P:"BASE_STD_PLAN", D:10.0}, gb=None, risk=None)
    s("M11", "Suspended SIM", {"dropped_at":"SP filter"}, sp=dict(ACCOUNT_STATUS="SUSPENDED"))
    s("M12", "KYC not verified", {"dropped_at":"SP filter"}, sp=dict(KYC_VERIFIED_FLAG="N"))
    s("M13", "Postpaid", {"dropped_at":"SP filter"}, sp=dict(CONNECTION_TYPE="POSTPAID"))
    s("M14", "Hybrid is eligible", {P:"BASE_STD_PLAN"}, sp=dict(CONNECTION_TYPE="HYBRID"), gb=1.5)
    s("M15", "Circle missing from region master", {"dropped_at":"RM join"}, circ="UNMAPPED")
    s("M16", "Tier has no plan", {"dropped_at":"PC join"}, circ="NOPLAN")
    s("M17", "Plan is for another week", {"dropped_at":"PC join"}, circ="OLDWEEK")
    s("M18", "Promo inactive", {"dropped_at":"Plan validity"}, circ="INACTIVE")
    s("M19", "Promo ended yesterday", {"dropped_at":"Plan validity"}, circ="EXPIRED")
    s("M20", "On DND list", {"dropped_at":"DND exclusion"}, dnd=True)
    return c

def sql_parts(c):
    day = f"DATE '{c.today.isoformat()}'"
    base = "SP.ACCOUNT_STATUS='ACTIVE' AND SP.KYC_VERIFIED_FLAG='Y' AND SP.CONNECTION_TYPE IN ('PREPAID','HYBRID')"
    rm = "JOIN RM ON SP.CIRCLE_CODE=RM.CIRCLE_CODE"
    pc = f"JOIN PC ON RM.REGION_TIER=PC.TARGET_TIER AND PC.EFFECTIVE_WEEK='{c.week}'"
    valid = f"PC.IS_PROMO_ACTIVE=1 AND {day} BETWEEN PC.START_DT AND PC.END_DT"
    dnd = "NOT EXISTS (SELECT 1 FROM DND WHERE DND.MSISDN=SP.MSISDN)"
    target = f"""
WITH j AS (
 SELECT CAST(RIGHT(SP.MSISDN,5) AS INTEGER) SK, SP.MSISDN, RM.REGION_TIER, UPPER(TRIM(RM.CIRCLE_NAME)) REGION_NAME, PC.*,
  CASE WHEN date_diff('day',SP.ACTIVATION_DATE,{day})<90 THEN 'NEW_USER'
       WHEN date_diff('day',SP.ACTIVATION_DATE,{day})<=365 THEN 'MID_TENURE' ELSE 'LOYAL' END TENURE_BUCKET,
  ROUND(COALESCE(WU.TOTAL_BYTES_7D,0)/1073741824.0/7,2) GB, CR.RISK_SCORE RISK
 FROM SP {rm}
 LEFT JOIN WU ON SP.MSISDN=WU.MSISDN AND WU.WEEK_ID='{c.week}'
 {pc}
 LEFT JOIN CR ON SP.MSISDN=CR.MSISDN AND CR.SCORE_DATE={day}-1
 WHERE {base} AND {valid} AND {dnd}),
e AS (
 SELECT * FROM j WHERE
    PLAN_ID='BASE_STD_PLAN'
 OR (PLAN_ID='WK_WINBACK_FREE_1GB' AND GB=0 AND RISK>=0.80)
 OR (PLAN_ID='WK_UNLIM_5G_PRO' AND REGION_TIER='TIER_1_METRO' AND TENURE_BUCKET='LOYAL' AND GB>=2 AND RISK>=0.75)
 OR (PLAN_ID='WK_STARTER_DATA_PACK' AND REGION_TIER='TIER_1_METRO' AND TENURE_BUCKET='NEW_USER' AND GB<1)
 OR (PLAN_ID='WK_VALUE_COMBO_299' AND REGION_TIER='TIER_2_URBAN' AND TENURE_BUCKET='MID_TENURE' AND GB BETWEEN 1 AND 1.99 AND RISK>=0.50)
 OR (PLAN_ID='WK_VOICE_SAVER_99' AND REGION_TIER='TIER_3_RURAL' AND GB<0.50)
 QUALIFY ROW_NUMBER() OVER (PARTITION BY MSISDN ORDER BY PRIORITY_RANK)=1),
d AS (
 SELECT *, CASE WHEN PLAN_ID='WK_WINBACK_FREE_1GB' THEN 100.0 WHEN RISK>=0.75 AND TENURE_BUCKET='LOYAL' THEN BASE_DISC_PCT+15
   WHEN RISK>=0.50 THEN BASE_DISC_PCT+5 ELSE BASE_DISC_PCT END DISCOUNT_PCT FROM e)
SELECT SK, RIGHT(TRIM(MSISDN),10) SUBSCRIBER_ID, REGION_NAME, TENURE_BUCKET, GB AVG_DAILY_DATA_GB, PLAN_ID OFFERED_PLAN_CODE,
 DISCOUNT_PCT, ROUND(MRP_PRICE*(1-DISCOUNT_PCT/100),2) FINAL_OFFER_PRICE, END_DT + INTERVAL '23:59:59' OFFER_EXPIRY_TS, {day} ETL_LOAD_DATE
FROM d ORDER BY SK"""
    k = "SELECT DISTINCT CAST(RIGHT(SP.MSISDN,5) AS INTEGER) FROM SP "
    funnel = [("SP filter", f"{k} WHERE {base}"), ("RM join", f"{k} {rm} WHERE {base}"),
              ("PC join", f"{k} {rm} {pc} WHERE {base}"), ("Plan validity", f"{k} {rm} {pc} WHERE {base} AND {valid}"),
              ("DND exclusion", f"{k} {rm} {pc} WHERE {base} AND {valid} AND {dnd}")]
    return target, funnel

NOTES = [
 ("The join logic matches plans by region tier only. It does not say how Business_Rules_Lookup picks the plan.", "A plan is eligible if its rule matches; BASE_STD_PLAN otherwise."),
 ("Rules overlap (R05 with R02 and R04) and no precedence is given.", "R05 (winback) wins."),
 ("R05 says 100% discount, but the DISCOUNT_PCT formula never produces 100.", "100% for the winback plan."),
 ("Extra Discount is written as 0.15 / 0.05 in the rules and +15 / +5 in the mapping.", "Percentage points (+15 / +5)."),
 ("R01 requires LOYAL and 2 GB, but the +15 formula does not check usage or plan (see M03).", "Followed the mapping formula."),
 ("MSISDN joins use the raw value. If usage, churn or DND tables store 10 digits and the profile has 91 + 10, rows silently fail to match, and DND users could receive offers.", "All tables use the same 12-digit format. Please confirm."),
]
