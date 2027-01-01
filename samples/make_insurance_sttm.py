"""Creates a made-up motor insurance STTM (dummy data) for trying the AI flow."""
import openpyxl
S = {
 "Joins_Filters": [["Step","Alias","Table","Join Type","Condition","Filter"],
  [1,"CLM","RAW.CLAIMS","BASE","","CLM.CLAIM_STATUS IN ('APPROVED','SETTLED')"],
  [2,"POL","RAW.POLICIES","INNER","CLM.POLICY_ID = POL.POLICY_ID AND CLM.LOSS_DATE BETWEEN POL.START_DATE AND POL.END_DATE","POL.PRODUCT = 'MOTOR'"],
  [3,"CUS","RAW.CUSTOMERS","INNER","POL.CUSTOMER_ID = CUS.CUSTOMER_ID",""],
  [4,"GAR","REF.GARAGES","LEFT","CLM.GARAGE_ID = GAR.GARAGE_ID","GAR.IS_BLACKLISTED = 'N'"],
  [5,"FRD","RAW.FRAUD_FLAGS","EXCLUDE","CLM.CLAIM_ID = FRD.CLAIM_ID","Exclude claims with STATUS = 'OPEN'"]],
 "Field_Mapping": [["Target Column","Type","Rule","Default"],
  ["CLAIM_ID","VARCHAR","CLM.CLAIM_ID","Reject if null"],
  ["CUSTOMER_NAME","VARCHAR","UPPER(TRIM(CUS.FULL_NAME))","'UNKNOWN'"],
  ["POLICY_AGE_DAYS","INT","Days from POL.START_DATE to CLM.LOSS_DATE",""],
  ["EARLY_CLAIM_FLG","CHAR(1)","'Y' if POLICY_AGE_DAYS < 30 else 'N'",""],
  ["PAYABLE_AMT","DECIMAL(12,2)","LEAST(CLM.CLAIM_AMT - POL.DEDUCTIBLE, POL.SUM_INSURED), never below 0","0"],
  ["GARAGE_TYPE","VARCHAR","'NETWORK' if GAR.IS_NETWORK = 'Y' else 'NON_NETWORK'","'NON_NETWORK'"],
  ["SETTLEMENT_BAND","VARCHAR","PAYABLE_AMT >= 100000 'HIGH'; >= 25000 'MEDIUM'; else 'LOW'",""]],
}
wb = openpyxl.Workbook(); wb.remove(wb.active)
for name, rows in S.items():
    ws = wb.create_sheet(name)
    for r in rows: ws.append(r)
    for c in ws["A"] + ws[1]: c.font = openpyxl.styles.Font(bold=True)
    for col in "ABCDEF": ws.column_dimensions[col].width = 28
wb.save("samples/Insurance_Claims_STTM.xlsx")
