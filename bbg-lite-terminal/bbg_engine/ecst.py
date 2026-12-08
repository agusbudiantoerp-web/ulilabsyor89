"""
ECST - World Economic Statistics
Replika menu: Standard Views | Custom Views | Economic Reports ; Country selector (+Browse) ; Search and Filter ;
Settings ; Export ; pohon "Key Indicators" 16 grup ; kontrol Source / Transformation / Range / Frequency ;
tab view (GDP Components, Contributions..., By State, Annual GDP, By Province ...).
"""
from __future__ import annotations
import pandas as pd, numpy as np
from .core import (fetch, transform_series, resample_series, period_label, infer_freq_name, TRANSFORMS,
                   load_json, save_json, warn)

# ----------------------------------------------------------------------------- negara (dropdown pada screenshot)
COUNTRIES = {  # nama: (ISO3 World Bank/IMF, bendera-kode)
    "United States of America": "USA", "Indonesia": "IDN", "British Virgin Islands": "VGB",
    "European Union": "EUU", "China": "CHN", "Germany": "DEU", "United Kingdom": "GBR",
    "Japan": "JPN", "France": "FRA", "South Korea": "KOR",
}
SOURCES = {"United States of America": ["Bureau of Economic Analysis", "Bureau of Labor Statistics", "Federal Reserve / FRED"],
           "Indonesia": ["Badan Pusat Statistik Indonesia", "Bank Indonesia", "World Bank"]}
DEFAULT_TF = {"United States of America": "QoQ% SAAR", "Indonesia": "YoY% NSA"}
FREQS = ["Daily", "Weekly", "Monthly", "Quarterly", "Annual"]

# 16 grup pada sidebar "Key Indicators"
GROUPS = ["National Accounts (GDP)", "Prices", "Labor Market", "Retail & Wholesale Sector", "Industrial Sector",
          "Manufacturing & Trade Inventories", "Services Sector", "Whole Economy Activity", "Surveys/Cyclical Indicators",
          "Housing and Real Estate", "Personal/Household Sector", "Intl Trade & BoP", "Government Finance & Debt",
          "Monetary Sector", "Financial Indicators", "Demographics"]

def R(d, label, prov, sid, tf="Level"): return dict(depth=d, label=label, prov=prov, sid=sid, tf=tf)
S = "QoQ% SAAR"

# ----------------------------------------------------------------------------- KATALOG AMERIKA SERIKAT (FRED mirror BEA/BLS/Fed)
US_REAL_GDP = [
    R(0, "Gross Domestic Product", "fred", "GDPC1", S),
    R(1, "Personal Consumption Expenditures", "fred", "PCECC96", S),
    R(2, "Goods", "fred", "DGDSRX1Q020SBEA", S),
    R(3, "Durable Goods", "fred", "PCDGCC96", S), R(3, "Nondurable Goods", "fred", "PCNDGC96", S),
    R(2, "Services", "fred", "PCESVC96", S),
    R(1, "Gross Private Domestic Investment", "fred", "GPDIC1", S),
    R(2, "Fixed Investment", "fred", "FPIC1", S),
    R(3, "Nonresidential", "fred", "PNFIC1", S), R(3, "Residential", "fred", "PRFIC1", S),
    R(2, "Change in Private Inventories (USD bn)", "fred", "CBIC1", "Level"),
    R(1, "Net Exports of Goods & Services (USD bn)", "fred", "NETEXC", "Level"),
    R(2, "Exports", "fred", "EXPGSC1", S), R(2, "Imports", "fred", "IMPGSC1", S),
    R(1, "Government Consumption Expenditures & Gross Investment", "fred", "GCEC1", S),
    R(2, "Federal", "fred", "A823RX1Q020SBEA", S), R(2, "State and Local", "fred", "A829RX1Q020SBEA", S),
]
US_NOM_GDP = [
    R(0, "Gross Domestic Product", "fred", "GDP", S), R(1, "Personal Consumption Expenditures", "fred", "PCEC", S),
    R(2, "Durable Goods", "fred", "PCDG", S), R(2, "Nondurable Goods", "fred", "PCND", S), R(2, "Services", "fred", "PCESV", S),
    R(1, "Gross Private Domestic Investment", "fred", "GPDI", S), R(2, "Fixed Investment", "fred", "FPI", S),
    R(3, "Nonresidential", "fred", "PNFI", S), R(3, "Residential", "fred", "PRFI", S),
    R(1, "Net Exports", "fred", "NETEXP", "Level"), R(2, "Exports", "fred", "EXPGS", S), R(2, "Imports", "fred", "IMPGS", S),
    R(1, "Government Consumption & Gross Investment", "fred", "GCE", S)]
US_DEFLATORS = [
    R(0, "GDP Price Deflator", "fred", "GDPDEF", S), R(1, "PCE Price Index", "fred", "DPCERD3Q086SBEA", S),
    R(1, "Core PCE Price Index", "fred", "DPCCRD3Q086SBEA", S), R(1, "Goods", "fred", "DGDSRD3Q086SBEA", S),
    R(1, "Services", "fred", "DSERRD3Q086SBEA", S), R(1, "Gross Private Domestic Investment", "fred", "A006RD3Q086SBEA", S),
    R(1, "Government", "fred", "A822RD3Q086SBEA", S)]
US_CONTRIB = [
    R(0, "Real GDP (% chg, saar)", "fred", "A191RL1Q225SBEA"),
    R(1, "Contribution: Personal Consumption", "fred", "DPCERY2Q224SBEA"),
    R(1, "Contribution: Gross Private Domestic Investment", "fred", "A006RY2Q224SBEA"),
    R(1, "Contribution: Net Exports", "fred", "A019RY2Q224SBEA"),
    R(1, "Contribution: Government", "fred", "A822RY2Q224SBEA")]
US_GOVT = [R(0, "Government Consumption & Gross Investment (real)", "fred", "GCEC1", S),
           R(1, "Federal", "fred", "A823RX1Q020SBEA", S), R(1, "State and Local", "fred", "A829RX1Q020SBEA", S),
           R(1, "Federal Gross Investment (nominal)", "fred", "A787RC1Q027SBEA", S)]
US_ANNUAL = [R(0, "Real GDP (annual)", "fred", "GDPCA", "YoY%"), R(0, "Nominal GDP (annual)", "fred", "GDPA", "YoY%"),
             R(0, "Real GDP per Capita", "fred", "A939RX0Q048SBEA", "YoY%")]
US_STATES = ["AL","AK","AZ","AR","CA","CO","CT","DE","FL","GA","HI","ID","IL","IN","IA","KS","KY","LA","ME","MD","MA","MI","MN",
             "MS","MO","MT","NE","NV","NH","NJ","NM","NY","NC","ND","OH","OK","OR","PA","RI","SC","SD","TN","TX","UT","VT","VA",
             "WA","WV","WI","WY"]
US_BY_STATE = [R(1, f"Real GDP - {st}", "fred", f"{st}RGSP", "YoY%") for st in US_STATES]
US_PER_CAPITA_STATE = [R(1, f"Real Per Capita Personal Income - {st}", "fred", f"{st}PCPI", "YoY%") for st in US_STATES]

def _view(**tabs): return dict(tabs=tabs)

US = {
 "National Accounts (GDP)": {
    "Real GDP by Expenditure": _view(**{"GDP Components": US_REAL_GDP, "Contributions to Percent Change in Real GDP": US_CONTRIB,
        "Government Consumption Expenditures & Gross Investment": US_GOVT,
        "GDP per Capita by MSA": [R(0, "Real GDP per Capita (US)", "fred", "A939RX0Q048SBEA", S)],
        "GDP per Capita by State": US_PER_CAPITA_STATE, "By State": US_BY_STATE, "Annual GDP": US_ANNUAL}),
    "Nominal GDP by Expenditure": _view(**{"GDP Components": US_NOM_GDP}),
    "GDP Deflators": _view(**{"Price Indexes": US_DEFLATORS}),
    "Annual Nominal GDP by Expenditure": _view(**{"Annual": [R(0, "Nominal GDP (annual)", "fred", "GDPA", "YoY%")]}),
    "Real GDP by Industry": _view(**{"Industry": [R(0, "Real Value Added: Private Industries", "fred", "VAPGDPR", S)]}),
    "Nominal GDP by Industry": _view(**{"Industry": [R(0, "Value Added: Private Industries", "fred", "VAPGDPMA", S)]}),
    "Gross Output": _view(**{"Gross Output": [R(0, "Gross Output (all industries)", "fred", "GOPPGDP", S)]}),
    "Nominal GDP by Income": _view(**{"Income": [R(0, "Gross Domestic Income", "fred", "GDI", S), R(1, "Compensation of Employees", "fred", "COE", S),
        R(1, "Corporate Profits (w/ IVA & CCAdj)", "fred", "CP", S), R(1, "Taxes on Production & Imports", "fred", "W009RC1Q027SBEA", S),
        R(1, "Proprietors' Income", "fred", "PROPINC", S), R(1, "Rental Income", "fred", "RENTIN", S)]}),
    "Real Gross National Product": _view(**{"GNP": [R(0, "Real GNP", "fred", "GNPC96", S)]}),
    "Nominal Gross National Product": _view(**{"GNP": [R(0, "Nominal GNP", "fred", "GNP", S)]}),
    "Government Tax Receipts": _view(**{"Receipts": [R(0, "Federal Government Current Tax Receipts", "fred", "W006RC1Q027SBEA", S),
        R(0, "State & Local Current Tax Receipts", "fred", "ASLTAX", S)]}),
    "Corporate Profits": _view(**{"Profits": [R(0, "Corporate Profits after Tax", "fred", "CP", S), R(0, "Corporate Profits Before Tax", "fred", "A446RC1Q027SBEA", S)]}),
    "Compensation of Employees": _view(**{"Compensation": [R(0, "Compensation of Employees", "fred", "COE", S), R(1, "Wages & Salaries", "fred", "A576RC1Q027SBEA", S)]}),
    "Gross Fixed Capital Formation": _view(**{"GFCF": [R(0, "Fixed Investment (real)", "fred", "FPIC1", S), R(1, "Nonresidential", "fred", "PNFIC1", S), R(1, "Residential", "fred", "PRFIC1", S)]}),
    "Monthly GDP": _view(**{"Monthly": [R(0, "Real GDP (quarterly proxy) - monthly GDP BEA tidak tersedia di FRED", "fred", "GDPC1", S)]}),
    "Financial Accounts (Flow of Funds)": _view(**{"Z.1": [R(0, "Households Net Worth", "fred", "TNWBSHNO", "Level"), R(0, "Household Debt", "fred", "CMDEBT", "Level"),
        R(0, "Nonfinancial Corporate Debt", "fred", "BCNSDODNS", "Level")]}),
    "National Income & Product Accounts": _view(**{"NIPA": [R(0, "National Income", "fred", "NICUR", S), R(0, "Personal Income", "fred", "PI", S), R(0, "Disposable Personal Income", "fred", "DSPI", S)]}),
    "System of National Accounts": _view(**{"SNA": [R(0, "Net Lending/Borrowing (Rest of World)", "fred", "NETFI", "Level")]}),
 },
 "Prices": {
    "Consumer Prices": _view(**{"CPI": [R(0, "CPI All Items", "fred", "CPIAUCSL", "YoY%"), R(1, "Food", "fred", "CPIUFDSL", "YoY%"), R(1, "Energy", "fred", "CPIENGSL", "YoY%"),
        R(1, "All Items ex Food & Energy (Core)", "fred", "CPILFESL", "YoY%"), R(2, "Shelter", "fred", "CUSR0000SAH1", "YoY%"), R(2, "Medical Care", "fred", "CPIMEDSL", "YoY%"),
        R(2, "Transportation", "fred", "CPITRNSL", "YoY%"), R(2, "Apparel", "fred", "CPIAPPSL", "YoY%")]}),
    "Producer Prices": _view(**{"PPI": [R(0, "PPI Final Demand", "fred", "PPIFIS", "YoY%"), R(0, "PPI All Commodities", "fred", "PPIACO", "YoY%")]}),
    "PCE Prices": _view(**{"PCE": [R(0, "PCE Price Index", "fred", "PCEPI", "YoY%"), R(0, "Core PCE", "fred", "PCEPILFE", "YoY%")]}),
    "Import/Export Prices": _view(**{"Trade prices": [R(0, "Import Price Index", "fred", "IR", "YoY%"), R(0, "Export Price Index", "fred", "IQ", "YoY%")]}),
    "Inflation Expectations": _view(**{"Expectations": [R(0, "5Y Breakeven", "fred", "T5YIE"), R(0, "10Y Breakeven", "fred", "T10YIE"), R(0, "UMich 1Y Expectation", "fred", "MICH")]}),
 },
 "Labor Market": {"Employment & Unemployment": _view(**{"Labor": [
    R(0, "Unemployment Rate (%)", "fred", "UNRATE"), R(0, "U-6 Unemployment (%)", "fred", "U6RATE"),
    R(0, "Nonfarm Payrolls (chg, 000s)", "fred", "PAYEMS", "Diff"), R(0, "Private Payrolls (chg, 000s)", "fred", "USPRIV", "Diff"),
    R(0, "Avg Hourly Earnings (yoy %)", "fred", "CES0500000003", "YoY%"), R(0, "Avg Weekly Hours", "fred", "AWHAETP"),
    R(0, "Labor Force Participation (%)", "fred", "CIVPART"), R(0, "Employment-Population Ratio (%)", "fred", "EMRATIO"),
    R(0, "Initial Jobless Claims", "fred", "ICSA"), R(0, "Continuing Claims", "fred", "CCSA"), R(0, "JOLTS Job Openings (000s)", "fred", "JTSJOL"),
    R(0, "Unit Labor Costs (yoy %)", "fred", "ULCNFB", "YoY%"), R(0, "Productivity (yoy %)", "fred", "OPHNFB", "YoY%")]})},
 "Retail & Wholesale Sector": {"Retail & Wholesale": _view(**{"Retail": [
    R(0, "Retail Sales (mom %)", "fred", "RSAFS", "MoM%"), R(0, "Retail Sales ex Autos (mom %)", "fred", "RSFSXMV", "MoM%"),
    R(0, "Retail Sales (yoy %)", "fred", "RSAFS", "YoY%"), R(0, "E-commerce Retail Sales", "fred", "ECOMSA", "YoY%"),
    R(0, "Wholesale Inventories (mom %)", "fred", "WHLSLRIMSA", "MoM%"), R(0, "Wholesale Sales (mom %)", "fred", "WHLSLRSMSA", "MoM%")]})},
 "Industrial Sector": {"Industrial Production": _view(**{"Industry": [
    R(0, "Industrial Production (mom %)", "fred", "INDPRO", "MoM%"), R(0, "Industrial Production (yoy %)", "fred", "INDPRO", "YoY%"),
    R(0, "Capacity Utilization (%)", "fred", "TCU"), R(0, "Manufacturing Output (yoy %)", "fred", "IPMAN", "YoY%"),
    R(0, "Mining Output (yoy %)", "fred", "IPMINE", "YoY%"), R(0, "Utilities Output (yoy %)", "fred", "IPUTIL", "YoY%")]})},
 "Manufacturing & Trade Inventories": {"Orders & Inventories": _view(**{"Orders": [
    R(0, "Durable Goods Orders (mom %)", "fred", "DGORDER", "MoM%"), R(0, "Core Capital Goods Orders (mom %)", "fred", "NEWORDER", "MoM%"),
    R(0, "Factory Orders (mom %)", "fred", "AMTMNO", "MoM%"), R(0, "Business Inventories (mom %)", "fred", "BUSINV", "MoM%"),
    R(0, "Inventory/Sales Ratio", "fred", "ISRATIO")]})},
 "Services Sector": {"Services": _view(**{"Services": [
    R(0, "Real PCE: Services (qoq saar %)", "fred", "PCESC96", S), R(0, "Services Employment (chg, 000s)", "fred", "SRVPRD", "Diff"),
    R(0, "Services CPI (yoy %)", "fred", "CUSR0000SASLE", "YoY%")]})},
 "Whole Economy Activity": {"Composite": _view(**{"Activity": [
    R(0, "Chicago Fed National Activity Index", "fred", "CFNAI"), R(0, "Philadelphia Fed Coincident Index", "fred", "USPHCI", "YoY%"),
    R(0, "Weekly Economic Index (Lewis-Mertens-Stock)", "fred", "WEI"), R(0, "Financial Stress Index (STL)", "fred", "STLFSI4")]})},
 "Surveys/Cyclical Indicators": {"Surveys": _view(**{"Surveys": [
    R(0, "UMich Consumer Sentiment", "fred", "UMCSENT"), R(0, "OECD CLI (US)", "fred", "USALOLITONOSTSAM"),
    R(0, "OECD Business Confidence", "fred", "BSCICP03USM665S"), R(0, "OECD Consumer Confidence", "fred", "CSCICP03USM665S"),
    R(0, "NFIB Small Business Optimism", "fred", "NFIBSBOI")]})},
 "Housing and Real Estate": {"Housing": _view(**{"Housing": [
    R(0, "Housing Starts (000s saar)", "fred", "HOUST"), R(0, "Building Permits (000s saar)", "fred", "PERMIT"),
    R(0, "New Home Sales (000s saar)", "fred", "HSN1F"), R(0, "Existing Home Sales (saar)", "fred", "EXHOSLUSM495S"),
    R(0, "Case-Shiller National HPI (yoy %)", "fred", "CSUSHPINSA", "YoY%"), R(0, "30Y Mortgage Rate (%)", "fred", "MORTGAGE30US"),
    R(0, "Median Sales Price of Houses Sold", "fred", "MSPUS")]})},
 "Personal/Household Sector": {"Household": _view(**{"Household": [
    R(0, "Personal Income (mom %)", "fred", "PI", "MoM%"), R(0, "Real Disposable Income (yoy %)", "fred", "DSPIC96", "YoY%"),
    R(0, "Personal Saving Rate (%)", "fred", "PSAVERT"), R(0, "Consumer Credit (mom %)", "fred", "TOTALSL", "MoM%"),
    R(0, "Household Debt Service Ratio (%)", "fred", "TDSP"), R(0, "Real PCE (mom %)", "fred", "PCEC96", "MoM%")]})},
 "Intl Trade & BoP": {"Trade & BoP": _view(**{"Trade": [
    R(0, "Trade Balance (USD mn)", "fred", "BOPGSTB"), R(0, "Exports of G&S (USD mn)", "fred", "BOPTEXP"),
    R(0, "Imports of G&S (USD mn)", "fred", "BOPTIMP"), R(0, "Current Account Balance (USD mn, qtr)", "fred", "IEABC"),
    R(0, "Broad Trade-Weighted USD Index", "fred", "DTWEXBGS")]})},
 "Government Finance & Debt": {"Fiscal": _view(**{"Fiscal": [
    R(0, "Federal Debt: Total Public Debt (USD mn)", "fred", "GFDEBTN"), R(0, "Federal Debt (% of GDP)", "fred", "GFDEGDQ188S"),
    R(0, "Federal Surplus/Deficit (USD mn)", "fred", "MTSDS133FMS"), R(0, "Federal Deficit (% of GDP)", "fred", "FYFSGDA188S"),
    R(0, "Interest Payments (USD bn)", "fred", "A091RC1Q027SBEA")]})},
 "Monetary Sector": {"Monetary": _view(**{"Monetary": [
    R(0, "Fed Funds Effective Rate (%)", "fred", "FEDFUNDS"), R(0, "M2 Money Stock (yoy %)", "fred", "M2SL", "YoY%"),
    R(0, "Monetary Base", "fred", "BOGMBASE"), R(0, "Fed Balance Sheet (WALCL)", "fred", "WALCL"), R(0, "Bank Reserves", "fred", "TOTRESNS"),
    R(0, "Bank Credit (yoy %)", "fred", "TOTBKCR", "YoY%")]})},
 "Financial Indicators": {"Markets": _view(**{"Markets": [
    R(0, "2Y Treasury (%)", "fred", "DGS2"), R(0, "10Y Treasury (%)", "fred", "DGS10"), R(0, "10Y-2Y Spread (%)", "fred", "T10Y2Y"),
    R(0, "10Y-3M Spread (%)", "fred", "T10Y3M"), R(0, "HY OAS (%)", "fred", "BAMLH0A0HYM2"), R(0, "IG OAS (%)", "fred", "BAMLC0A0CM"),
    R(0, "S&P 500", "fred", "SP500"), R(0, "VIX", "fred", "VIXCLS"), R(0, "USD/JPY", "fred", "DEXJPUS"), R(0, "USD/EUR", "fred", "DEXUSEU")]})},
 "Demographics": {"Population": _view(**{"Population": [
    R(0, "Population (000s)", "fred", "POPTHM"), R(0, "Working-age Population 15-64 (yoy %)", "fred", "LFWA64TTUSM647S", "YoY%"),
    R(0, "Population Growth (annual %)", "wb", "USA:SP.POP.GROW")]})},
}

# ----------------------------------------------------------------------------- KATALOG INDONESIA (World Bank + FRED/OECD + Yahoo + BPS custom)
def _wb(label, ind, d=0, tf="Level"): return R(d, label, "wb", f"IDN:{ind}", tf)
ID_GDP_COMP = [
    _wb("Real GDP (yoy %)", "NY.GDP.MKTP.KD.ZG"),
    _wb("Final Consumption Expenditure", "NE.CON.TETC.KD.ZG", 0),
    _wb("Household Final Consumption Expenditure", "NE.CON.PRVT.KD.ZG", 1),
    _wb("Government Final Consumption Expenditure", "NE.CON.GOVT.KD.ZG", 1),
    _wb("Gross Fixed Capital Formation", "NE.GDI.FTOT.KD.ZG", 0),
    _wb("Gross Capital Formation", "NE.GDI.TOTL.KD.ZG", 0),
    _wb("Exports of Goods and Services", "NE.EXP.GNFS.KD.ZG", 0),
    _wb("Imports of Goods and Services", "NE.IMP.GNFS.KD.ZG", 0)]
ID_IND = [_wb("Agriculture, Forestry & Fishing", "NV.AGR.TOTL.KD.ZG"), _wb("Industry (incl. Mining & Manufacturing)", "NV.IND.TOTL.KD.ZG"),
          _wb("Manufacturing", "NV.IND.MANF.KD.ZG", 1), _wb("Services", "NV.SRV.TOTL.KD.ZG")]
ID_NOM = [_wb("Nominal GDP (USD)", "NY.GDP.MKTP.CD"), _wb("GDP per Capita (USD)", "NY.GDP.PCAP.CD"),
          _wb("Household Consumption (% GDP)", "NE.CON.PRVT.ZS"), _wb("Government Consumption (% GDP)", "NE.CON.GOVT.ZS"),
          _wb("Gross Capital Formation (% GDP)", "NE.GDI.TOTL.ZS"), _wb("Exports (% GDP)", "NE.EXP.GNFS.ZS"), _wb("Imports (% GDP)", "NE.IMP.GNFS.ZS")]
ID = {
 "National Accounts (GDP)": {
    "Real GDP by Expenditure": _view(**{"GDP Components": ID_GDP_COMP, "By Province": []}),
    "Nominal GDP by Expenditure": _view(**{"GDP Components": ID_NOM}),
    "GDP Deflators": _view(**{"Deflators": [_wb("GDP Deflator (annual %)", "NY.GDP.DEFL.KD.ZG")]}),
    "Annual Nominal GDP by Expenditure": _view(**{"Annual": [_wb("Nominal GDP (USD)", "NY.GDP.MKTP.CD", 0, "YoY%")]}),
    "Real GDP by Industry": _view(**{"Industry": ID_IND}),
    "Nominal GDP by Industry": _view(**{"Industry": [_wb("Agriculture (% GDP)", "NV.AGR.TOTL.ZS"), _wb("Industry (% GDP)", "NV.IND.TOTL.ZS"), _wb("Services (% GDP)", "NV.SRV.TOTL.ZS")]}),
    "Real Gross National Product": _view(**{"GNP": [_wb("Real GNI (constant LCU)", "NY.GNP.MKTP.KN", 0, "YoY%")]}),
    "Nominal Gross National Product": _view(**{"GNP": [_wb("GNI (current USD)", "NY.GNP.MKTP.CD")]}),
 },
 "Prices": {"Consumer Prices": _view(**{"CPI": [R(0, "CPI (yoy %)", "fred", "IDNCPIALLMINMEI", "YoY%"), _wb("Inflation, consumer prices (annual %)", "FP.CPI.TOTL.ZG")]})},
 "Labor Market": {"Labor": _view(**{"Labor": [_wb("Unemployment (% labor force)", "SL.UEM.TOTL.ZS"), _wb("Labor Force Participation (%)", "SL.TLF.CACT.ZS"),
                                              _wb("Employment in Agriculture (%)", "SL.AGR.EMPL.ZS"), _wb("Employment in Industry (%)", "SL.IND.EMPL.ZS"), _wb("Employment in Services (%)", "SL.SRV.EMPL.ZS")]})},
 "Retail & Wholesale Sector": {"Retail": _view(**{"Retail": [R(0, "Retail Sales Index (OECD/FRED)", "fred", "IDNSLRTTO01IXOBM", "YoY%")]})},
 "Industrial Sector": {"Industry": _view(**{"Industry": [R(0, "Industrial Production Index (FRED)", "fred", "IDNPROINDMISMEI", "YoY%"), _wb("Manufacturing value added (% GDP)", "NV.IND.MANF.ZS")]})},
 "Manufacturing & Trade Inventories": {"Mfg": _view(**{"Mfg": [R(0, "Manufacturing Production (FRED)", "fred", "IDNPRMNTO01IXOBM", "YoY%")]})},
 "Services Sector": {"Services": _view(**{"Services": [_wb("Services value added (% GDP)", "NV.SRV.TOTL.ZS"), _wb("International tourism receipts (USD)", "ST.INT.RCPT.CD")]})},
 "Whole Economy Activity": {"Activity": _view(**{"Activity": [R(0, "OECD CLI Indonesia", "fred", "IDNLOLITONOSTSAM")]})},
 "Surveys/Cyclical Indicators": {"Surveys": _view(**{"Surveys": [R(0, "Consumer Confidence (OECD)", "fred", "CSCICP03IDM665S"), R(0, "Business Confidence (OECD)", "fred", "BSCICP03IDM665S")]})},
 "Housing and Real Estate": {"Housing": _view(**{"Housing": [R(0, "Residential Property Price Index (BIS)", "fred", "QIDR628BIS", "YoY%")]})},
 "Personal/Household Sector": {"Household": _view(**{"Household": [_wb("Household consumption per capita (USD)", "NE.CON.PRVT.PC.KD"), _wb("Poverty headcount (national, %)", "SI.POV.NAHC")]})},
 "Intl Trade & BoP": {"Trade & BoP": _view(**{"Trade": [_wb("Current Account Balance (% GDP)", "BN.CAB.XOKA.GD.ZS"), _wb("Exports of G&S (USD)", "NE.EXP.GNFS.CD"),
                      _wb("Imports of G&S (USD)", "NE.IMP.GNFS.CD"), _wb("FDI net inflows (% GDP)", "BX.KLT.DINV.WD.GD.ZS"), _wb("Total reserves (USD)", "FI.RES.TOTL.CD")]})},
 "Government Finance & Debt": {"Fiscal": _view(**{"Fiscal": [_wb("Central Govt Debt (% GDP)", "GC.DOD.TOTL.GD.ZS"), _wb("Tax revenue (% GDP)", "GC.TAX.TOTL.GD.ZS"), _wb("Net lending/borrowing (% GDP)", "GC.NLD.TOTL.GD.ZS")]})},
 "Monetary Sector": {"Monetary": _view(**{"Monetary": [R(0, "BI Policy Rate (FRED/OECD proxy)", "fred", "IRSTCB01IDM156N"), _wb("Broad money (% GDP)", "FM.LBL.BMNY.GD.ZS"), _wb("Domestic credit to private sector (% GDP)", "FS.AST.PRVT.GD.ZS")]})},
 "Financial Indicators": {"Markets": _view(**{"Markets": [R(0, "10Y Govt Bond Yield (FRED/OECD)", "fred", "IRLTLT01IDM156N"), R(0, "USD/IDR", "yf", "IDR=X"), R(0, "IHSG (JCI)", "yf", "^JKSE"),
                          _wb("Bank NPL to gross loans (%)", "FB.AST.NPER.ZS"), _wb("Bank capital to assets (%)", "FB.BNK.CAPA.ZS")]})},
 "Demographics": {"Population": _view(**{"Population": [_wb("Population", "SP.POP.TOTL"), _wb("Population growth (%)", "SP.POP.GROW"), _wb("Life expectancy", "SP.DYN.LE00.IN"), _wb("Urban population (%)", "SP.URB.TOTL.IN.ZS")]})},
}

# ----------------------------------------------------------------------------- katalog generik (negara lain: World Bank)
WB_GENERIC = {
 "National Accounts (GDP)": [("Real GDP growth (%)", "NY.GDP.MKTP.KD.ZG"), ("Nominal GDP (USD)", "NY.GDP.MKTP.CD"), ("GDP per capita (USD)", "NY.GDP.PCAP.CD"),
                             ("Household consumption growth (%)", "NE.CON.PRVT.KD.ZG"), ("Government consumption growth (%)", "NE.CON.GOVT.KD.ZG"),
                             ("Gross fixed capital formation growth (%)", "NE.GDI.FTOT.KD.ZG"), ("Exports growth (%)", "NE.EXP.GNFS.KD.ZG"), ("Imports growth (%)", "NE.IMP.GNFS.KD.ZG")],
 "Prices": [("Inflation, CPI (%)", "FP.CPI.TOTL.ZG"), ("GDP deflator (%)", "NY.GDP.DEFL.KD.ZG")],
 "Labor Market": [("Unemployment (%)", "SL.UEM.TOTL.ZS"), ("Labor force participation (%)", "SL.TLF.CACT.ZS")],
 "Industrial Sector": [("Industry value added (% GDP)", "NV.IND.TOTL.ZS"), ("Manufacturing value added (% GDP)", "NV.IND.MANF.ZS")],
 "Services Sector": [("Services value added (% GDP)", "NV.SRV.TOTL.ZS")],
 "Intl Trade & BoP": [("Current account (% GDP)", "BN.CAB.XOKA.GD.ZS"), ("Exports (% GDP)", "NE.EXP.GNFS.ZS"), ("Imports (% GDP)", "NE.IMP.GNFS.ZS"), ("FDI inflows (% GDP)", "BX.KLT.DINV.WD.GD.ZS")],
 "Government Finance & Debt": [("Central govt debt (% GDP)", "GC.DOD.TOTL.GD.ZS"), ("Tax revenue (% GDP)", "GC.TAX.TOTL.GD.ZS")],
 "Monetary Sector": [("Broad money (% GDP)", "FM.LBL.BMNY.GD.ZS"), ("Domestic credit to private sector (% GDP)", "FS.AST.PRVT.GD.ZS"), ("Real interest rate (%)", "FR.INR.RINR")],
 "Financial Indicators": [("Stock market capitalization (% GDP)", "CM.MKT.LCAP.GD.ZS"), ("Bank NPL (% gross loans)", "FB.AST.NPER.ZS")],
 "Demographics": [("Population", "SP.POP.TOTL"), ("Population growth (%)", "SP.POP.GROW"), ("Life expectancy", "SP.DYN.LE00.IN")],
}

def catalog(country: str) -> dict:
    if country == "United States of America": return US
    if country == "Indonesia": return ID
    iso = COUNTRIES.get(country, "USA")
    cat = {}
    for g in GROUPS:
        rows = [R(0, l, "wb", f"{iso}:{i}") for l, i in WB_GENERIC.get(g, [])]
        cat[g] = {"All indicators": _view(**{"Indicators": rows})} if rows else {}
    return cat

def tree(country: str) -> dict:
    """{grup: [node,...]} - persis pohon sidebar. Grup tanpa data tetap tampil (list kosong)."""
    cat = catalog(country)
    return {g: list(cat.get(g, {}).keys()) for g in GROUPS}

def tabs_for(country, group, node) -> list[str]:
    return list(catalog(country).get(group, {}).get(node, {}).get("tabs", {}).keys())

# ----------------------------------------------------------------------------- engine view
def build_view(country, group, node, tab, tf=None, freq="Quarterly", start=None, end=None, fred_key=None,
               custom_rows: list[dict] | None = None, max_cols=12) -> pd.DataFrame:
    """Hasilkan tabel seperti layar ECST: baris indikator (indentasi hierarki) x kolom periode (terbaru di kiri) + Ticker."""
    rows = custom_rows if custom_rows is not None else catalog(country).get(group, {}).get(node, {}).get("tabs", {}).get(tab, [])
    out, labels = {}, []
    for r in rows:
        s = fetch(r["prov"], r["sid"], fred_key)
        use_tf = tf if tf and tf != "Default" else r["tf"]
        if s.empty:
            out[len(labels)] = (r, pd.Series(dtype=float)); labels.append(r); continue
        native = infer_freq_name(s)
        if freq in ("Monthly", "Quarterly", "Annual", "Weekly") and native != freq:
            order = ["Daily", "Weekly", "Monthly", "Quarterly", "Semi-Annual", "Annual"]
            if order.index(native) < order.index(freq if freq in order else "Annual"):   # hanya down-sampling
                s = resample_series(s, freq, "last" if r["tf"] == "Level" else "mean")
        s = transform_series(s, use_tf)
        if start is not None: s = s[s.index >= pd.Timestamp(start)]
        if end is not None: s = s[s.index <= pd.Timestamp(end)]
        out[len(labels)] = (r, s); labels.append(r)
    # kolom periode = gabungan indeks, terbaru dulu
    all_idx = sorted(set().union(*[set(s.index) for _, s in out.values()]) if out else [], reverse=True)[:max_cols]
    nf = infer_freq_name(pd.Series(0, index=pd.DatetimeIndex(sorted(all_idx)))) if len(all_idx) > 2 else freq
    data = []
    for k in range(len(labels)):
        r, s = out[k]
        row = {"Text": "    " * r["depth"] + r["label"], "Ticker": f"{r['prov'].upper()}:{r['sid']}"[:24]}
        for ts in all_idx:
            row[period_label(ts, nf if nf != "Semi-Annual" else "Monthly")] = s.get(ts, np.nan)
        data.append(row)
    return pd.DataFrame(data)

US_KEY = [  # (section, label, prov, sid, tf)
 ("National Accounts", "Real GDP (qoq %, saar)", "fred", "GDPC1", "QoQ% SAAR"), ("National Accounts", "Real GDP (yoy %)", "fred", "GDPC1", "YoY%"),
 ("National Accounts", "Personal Consumption (qoq %, saar)", "fred", "PCECC96", "QoQ% SAAR"), ("National Accounts", "Private Investment (qoq %, saar)", "fred", "GPDIC1", "QoQ% SAAR"),
 ("National Accounts", "Gov't Spending (qoq %, saar)", "fred", "GCEC1", "QoQ% SAAR"), ("National Accounts", "Change in Inventories (USD bn)", "fred", "CBIC1", "Level"),
 ("National Accounts", "Nominal GDP (USD bn)", "fred", "GDP", "Level"), ("National Accounts", "Nominal GDP (yoy %)", "fred", "GDP", "YoY%"),
 ("National Accounts", "GDP Price Deflator (qoq %, saar)", "fred", "GDPDEF", "QoQ% SAAR"), ("National Accounts", "Core PCE Deflator (qoq %, saar)", "fred", "DPCCRD3Q086SBEA", "QoQ% SAAR"),
 ("Consumer Prices", "Consumer Price Index (yoy %)", "fred", "CPIAUCSL", "YoY%"), ("Consumer Prices", "CPI ex-Food & Energy (yoy %)", "fred", "CPILFESL", "YoY%"),
 ("Consumer Prices", "PCE Price Index (yoy %)", "fred", "PCEPI", "YoY%"), ("Consumer Prices", "Core PCE (yoy %)", "fred", "PCEPILFE", "YoY%"),
 ("Producer Prices", "PPI Final Demand (yoy %)", "fred", "PPIFIS", "YoY%"),
 ("Labor Market", "Unemployment Rate (%)", "fred", "UNRATE", "Level"), ("Labor Market", "Nonfarm Payrolls (chg, 000s)", "fred", "PAYEMS", "Diff"),
 ("Labor Market", "Avg Hourly Earnings (yoy %)", "fred", "CES0500000003", "YoY%"), ("Labor Market", "Initial Jobless Claims", "fred", "ICSA", "Level"),
 ("Activity", "Retail Sales (mom %)", "fred", "RSAFS", "MoM%"), ("Activity", "Industrial Production (mom %)", "fred", "INDPRO", "MoM%"),
 ("Activity", "Capacity Utilization (%)", "fred", "TCU", "Level"), ("Activity", "Housing Starts (000s)", "fred", "HOUST", "Level"),
 ("Activity", "Consumer Sentiment (UMich)", "fred", "UMCSENT", "Level"),
 ("Trade & Fiscal", "Trade Balance (USD mn)", "fred", "BOPGSTB", "Level"), ("Trade & Fiscal", "Federal Debt (% GDP)", "fred", "GFDEGDQ188S", "Level"),
 ("Monetary & Financial", "Fed Funds Rate (%)", "fred", "FEDFUNDS", "Level"), ("Monetary & Financial", "10Y Treasury (%)", "fred", "DGS10", "Level"),
 ("Monetary & Financial", "M2 (yoy %)", "fred", "M2SL", "YoY%")]
ID_KEY = [
 ("National Accounts", "Real GDP (yoy %, annual)", "wb", "IDN:NY.GDP.MKTP.KD.ZG", "Level"), ("National Accounts", "Nominal GDP (USD)", "wb", "IDN:NY.GDP.MKTP.CD", "Level"),
 ("National Accounts", "IMF WEO Real GDP growth (%)", "imf", "NGDP_RPCH:IDN", "Level"),
 ("Consumer Prices", "CPI (yoy %)", "fred", "IDNCPIALLMINMEI", "YoY%"), ("Consumer Prices", "IMF WEO Inflation (avg, %)", "imf", "PCPIPCH:IDN", "Level"),
 ("Labor Market", "Unemployment (%)", "imf", "LUR:IDN", "Level"),
 ("Trade & Fiscal", "Current Account (% GDP)", "imf", "BCA_NGDPD:IDN", "Level"), ("Trade & Fiscal", "Govt Net Lending (% GDP)", "imf", "GGXCNL_NGDP:IDN", "Level"),
 ("Trade & Fiscal", "Govt Gross Debt (% GDP)", "imf", "GGXWDG_NGDP:IDN", "Level"),
 ("Monetary & Financial", "BI Policy Rate (%)", "fred", "IRSTCB01IDM156N", "Level"), ("Monetary & Financial", "10Y Govt Yield (%)", "fred", "IRLTLT01IDM156N", "Level"),
 ("Monetary & Financial", "USD/IDR", "yf", "IDR=X", "Level"), ("Monetary & Financial", "IHSG", "yf", "^JKSE", "Level")]

def key_indicators(country: str, n_periods=6, fred_key=None) -> pd.DataFrame:
    """Layar default 'Key Indicators - <Country>'."""
    if country == "United States of America": spec = US_KEY
    elif country == "Indonesia": spec = ID_KEY
    else:
        iso = COUNTRIES.get(country, "USA")
        spec = [("Key", l, "wb", f"{iso}:{i}", "Level") for g in ("National Accounts (GDP)", "Prices", "Labor Market", "Intl Trade & BoP")
                for l, i in WB_GENERIC[g][:3]]
    rows = []
    for sec, label, prov, sid, tf in spec:
        s = transform_series(fetch(prov, sid, fred_key), tf)
        tail = s.tail(n_periods)
        row = {"Section": sec, "Text": label, "Ticker": f"{sid}"[:22],
               "Latest": tail.iloc[-1] if len(tail) else np.nan, "Prior": tail.iloc[-2] if len(tail) > 1 else np.nan,
               "As of": tail.index[-1].date() if len(tail) else None}
        for ts, v in tail.iloc[::-1].items(): row[period_label(ts, infer_freq_name(s))] = v
        rows.append(row)
    return pd.DataFrame(rows)

# ----------------------------------------------------------------------------- Search and Filter
def search_indicators(keyword: str, country: str | None = None) -> pd.DataFrame:
    kw = keyword.lower().strip(); hits = []
    for c in ([country] if country else list(COUNTRIES)):
        for g, nodes in catalog(c).items():
            for n, v in nodes.items():
                for t, rows in v["tabs"].items():
                    for r in rows:
                        if kw in r["label"].lower() or kw in r["sid"].lower() or kw in g.lower() or kw in n.lower():
                            hits.append(dict(Country=c, Group=g, Node=n, Tab=t, Indicator=r["label"], Provider=r["prov"], Ticker=r["sid"]))
    return pd.DataFrame(hits)

# ----------------------------------------------------------------------------- Custom Views (disimpan lokal)
def list_custom_views() -> dict: return load_json("ecst_custom_views.json", {})
def save_custom_view(name: str, rows: list[dict]):
    v = list_custom_views(); v[name] = rows; save_json("ecst_custom_views.json", v)
def delete_custom_view(name: str):
    v = list_custom_views(); v.pop(name, None); save_json("ecst_custom_views.json", v)

# ----------------------------------------------------------------------------- Economic Reports
REPORT_LINKS = {
 "United States of America": [("GDP", "BEA", "https://www.bea.gov/data/gdp/gross-domestic-product", "GDPC1"), ("CPI", "BLS", "https://www.bls.gov/cpi/", "CPIAUCSL"),
    ("Employment Situation", "BLS", "https://www.bls.gov/ces/", "PAYEMS"), ("FOMC Statement", "Federal Reserve", "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm", "FEDFUNDS"),
    ("PCE", "BEA", "https://www.bea.gov/data/personal-consumption-expenditures-price-index", "PCEPI"), ("Industrial Production", "Federal Reserve", "https://www.federalreserve.gov/releases/g17/current/", "INDPRO")],
 "Indonesia": [("PDB / GDP", "BPS", "https://www.bps.go.id/id/statistics-table?subject=529", "NGDP_RPCH:IDN"), ("Inflasi / CPI", "BPS", "https://www.bps.go.id/id/statistics-table?subject=3", "IDNCPIALLMINMEI"),
    ("BI Board of Governors Meeting", "Bank Indonesia", "https://www.bi.go.id/en/publikasi/ruang-media/news-release/", "IRSTCB01IDM156N"),
    ("Neraca Perdagangan", "BPS", "https://www.bps.go.id/id/statistics-table?subject=8", None), ("Laporan Stabilitas Sistem Keuangan", "OJK/BI", "https://www.ojk.go.id/", None)],
}
def economic_reports(country: str, fred_key=None) -> pd.DataFrame:
    rows = []
    for name, agency, url, sid in REPORT_LINKS.get(country, [("World Economic Outlook", "IMF", "https://www.imf.org/en/Publications/WEO", None),
                                                           ("Data Portal", "World Bank", "https://data.worldbank.org/", None)]):
        last, val = None, np.nan
        if sid:
            prov = "imf" if ":" in sid else "fred"
            s = fetch(prov, sid, fred_key)
            if not s.empty: last, val = s.index[-1].date(), s.iloc[-1]
        rows.append({"Report": name, "Agency": agency, "Last observation": last, "Last value": val, "Link": url})
    return pd.DataFrame(rows)

# ----------------------------------------------------------------------------- BPS (By Province dsb.)
def bps_view(var_id, key, domain="0000") -> pd.DataFrame:
    from .core import bps_data
    df = bps_data(var_id, key, domain)
    if df.empty: return df
    try:
        return df.pivot_table(index=["vervar", "turvar"], columns="tahun", values="value", aggfunc="first").reset_index()
    except Exception:
        return df