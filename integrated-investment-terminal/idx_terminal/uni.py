import pandas as pd
S = [("BBCA","Bank Central Asia","Keuangan",6000,0.0,740),("BBRI","Bank Rakyat Indonesia","Keuangan",3090,-0.32,470),
("BMRI","Bank Mandiri","Keuangan",4060,1.0,380),("BBNI","Bank Negara Indonesia","Keuangan",3640,0.83,140),
("AMMN","Amman Mineral","Barang Baku",3460,2.67,250),("BRPT","Barito Pacific","Barang Baku",770,-2.53,80),
("ANTM","Aneka Tambang","Barang Baku",2740,0.74,66),("TPIA","Chandra Asri","Barang Baku",1330,1.92,115),
("DCII","DCI Indonesia","Teknologi",138825,-3.53,330),("GOTO","GoTo Gojek Tokopedia","Teknologi",70,3.85,85),
("ASII","Astra International","Industri",5725,-0.43,230),("UNTR","United Tractors","Industri",23625,-0.74,88),
("ICBP","Indofood CBP","Konsumen Primer",7225,1.76,84),("INDF","Indofood","Konsumen Primer",7400,2.78,65),
("HMSP","HM Sampoerna","Konsumen Primer",640,1.59,74),("UNVR","Unilever Indonesia","Konsumen Primer",1700,2.1,65),
("BYAN","Bayan Resources","Energi",9750,1.04,325),("DSSA","Dian Swastatika","Energi",580,2.65,190),
("BUMI","Bumi Resources","Energi",148,4.96,55),("PGAS","Perusahaan Gas Negara","Energi",1555,0.97,38),
("ADRO","Alamtri Resources","Energi",2450,0.82,75),("PTBA","Bukit Asam","Energi",3050,1.67,35),
("BREN","Barito Renewables","Infrastruktur",2380,9.68,320),("TLKM","Telkom Indonesia","Infrastruktur",2110,3.43,209),
("CDIA","Chandra Daya","Infrastruktur",404,0.0,50),("ISAT","Indosat","Infrastruktur",2300,2.17,65),
("MPRO","Maha Properti","Properti",11425,0.0,20),("SRAJ","Sejahteraraya","Kesehatan",10200,-2.86,15),("KLBF","Kalbe Farma","Kesehatan",1450,0.61,68)]
DF0 = pd.DataFrame(S, columns=["Kode", "Nama", "Sektor", "Harga", "Ubah %", "Kap (T)"])
SEKX = {"BBTN":"Keuangan","BRIS":"Keuangan","ARTO":"Keuangan","GGRM":"Konsumen Primer","EXCL":"Infrastruktur","MDKA":"Barang Baku","MEDC":"Energi","SMGR":"Barang Baku","INKP":"Barang Baku","AKRA":"Energi","CPIN":"Konsumen Primer","JPFA":"Konsumen Primer","MAPI":"Konsumen Non-Primer","MNCN":"Konsumen Non-Primer","SIDO":"Kesehatan","ESSA":"Barang Baku","TOWR":"Infrastruktur","JSMR":"Infrastruktur","ITMG":"Energi","INCO":"Barang Baku","PWON":"Properti","BSDE":"Properti","CTRA":"Properti","ACES":"Konsumen Non-Primer","MIKA":"Kesehatan","INTP":"Barang Baku","HRUM":"Energi","TINS":"Barang Baku","ERAA":"Konsumen Non-Primer","SCMA":"Konsumen Non-Primer",
        "DNET":"Keuangan","BDMN":"Keuangan","BINA":"Keuangan","BTPN":"Keuangan","MORA":"Infrastruktur","PGUN":"Konsumen Primer","PANI":"Properti"}
X = ["BBTN","BRIS","ARTO","GGRM","EXCL","MDKA","MEDC","SMGR","INKP","AKRA","CPIN","JPFA","MAPI","MNCN","SIDO","ESSA","TOWR","JSMR","ITMG","INCO","PWON","BSDE","CTRA","ACES","MIKA","INTP","HRUM","TINS","ERAA","SCMA"]
SCR = list(dict.fromkeys(list(DF0.Kode) + X))
THEMES = {
 "Commodities & Energy": {"Coal": ["ADRO","BUMI","BYAN","ITMG","PTBA","HRUM","INDY","GEMS","DSSA","TOBA"], "CPO & Palm Oil": ["AALI","LSIP","SSMS","TAPG","DSNG","SIMP","TBLA"],
   "Gas & LNG Infrastructure": ["PGAS","AKRA","RAJA","ELSA"], "Gold Miners & Jewelry": ["MDKA","AMMN","ANTM","BRMS","PSAB"], "Nickel Complex": ["INCO","NCKL","MBMA","ANTM","HRUM"],
   "Oil & Gas": ["MEDC","ENRG","ELSA","RAJA","PGAS"], "Petrochemicals & Chemicals": ["TPIA","BRPT","ESSA","EKAD"], "Tin, Copper & Base Metals": ["TINS","AMMN","ANTM","MDKA"]},
 "Financials": {"Conventional Big Banks": ["BBCA","BBRI","BMRI","BBNI"], "Digital Banks": ["ARTO","BBYB","AGRO"], "Mid-Tier Banks": ["BBTN","BJBR","BJTM","NISP","BNGA"]},
 "Consumer": {"Staples & Food": ["ICBP","INDF","UNVR","MYOR","CPIN","JPFA","GGRM","HMSP"], "Retail": ["ACES","MAPI","ERAA","AMRT","LPPF","MIDI"], "Healthcare & Pharma": ["KLBF","SIDO","MIKA","HEAL","SILO"]},
 "Infrastructure & Property": {"Telco & Towers": ["TLKM","ISAT","EXCL","TOWR","MTEL","TBIG"], "Toll & Logistics": ["JSMR","CMNP","SMDR","ASSA"], "Property & Developers": ["BSDE","CTRA","PWON","SMRA","PANI","MPRO"], "Cement & Construction": ["SMGR","INTP","WIKA","PTPP","ADHI"]},
 "Technology": {"Tech & Data Center": ["GOTO","BUKA","EMTK","DCII","MTDL"]}}
GROUPS = {"Danantara (BUMN)": ["ANTM","BBNI","BBRI","BBTN","BMRI","BRIS","GIAA","JSMR","KRAS","MTEL","PGAS","PGEO","PTBA","SMGR","TLKM"], "Sinarmas Group": ["INKP","TKIM","SMAR","BSDE","DSSA","SMMA","DUTI"],
 "Salim Group": ["INDF","ICBP","LSIP","SIMP","DNET"], "TNT-Saratoga-Adaro": ["ADRO","MDKA","SRTG","AADI","ADMR","MBMA"], "Lippo Group": ["LPKR","LPCK","LPPF","MPPA","SILO"],
 "Astra - Jardine Matheson": ["ASII","UNTR","AALI","AUTO","ASGR"], "Barito Group (Prajogo Pangestu)": ["BRPT","TPIA","BREN","CUAN","PTRO","CDIA"], "Bakrie Group": ["BUMI","BRMS","ENRG","DEWA","UNSP","ELTY"],
 "Emtek Group": ["EMTK","SCMA","BUKA"], "MNC Group": ["MNCN","BMTR","MSIN"], "Gajah Tunggal - MAP Group": ["MAPI","MAPA"]}
DIVU = ["BBCA","BBRI","BMRI","BBNI","TLKM","ASII","UNTR","ADRO","PTBA","ITMG","BYAN","HMSP","GGRM","ICBP","INDF","UNVR","PGAS","AKRA","SMGR","INTP","JSMR","KLBF","SIDO","MYOR","ACES","LPPF","MAPI","BJBR","BBTN","TOWR","MTEL","EXCL","ISAT","CPIN","BSSR","SCMA","TAPG","TOTL","MPMX","WIIM"]
HSC = ["DNET","BDMN","BINA","BTPN","BREN","CDIA","MORA","HMSP","PGUN","MPRO","PANI"]
FUTG = {"Indeks dunia": [("Dow Jones","^DJI"),("Nasdaq","^IXIC"),("S&P 500","^GSPC"),("FTSE 100","^FTSE"),("DAX","^GDAXI"),("CAC 40","^FCHI"),("Nikkei 225","^N225"),("Hang Seng","^HSI"),("Shanghai","000001.SS"),("KOSPI","^KS11"),("Straits Times","^STI")],
 "Indonesia": [("IHSG","^JKSE"),("LQ45","^JKLQ45")], "Suku bunga & volatilitas": [("US 5Y yield %","^FVX"),("US 10Y yield %","^TNX"),("US 30Y yield %","^TYX"),("VIX","^VIX")],
 "Komoditas": [("Brent","BZ=F"),("WTI","CL=F"),("Emas","GC=F"),("Perak","SI=F"),("Batu bara Newcastle","MTF=F"),("Tembaga","HG=F")],
 "Mata uang": [("USD/IDR","USDIDR=X"),("Indeks dolar","DX-Y.NYB"),("EUR/USD","EURUSD=X"),("SGD/IDR","SGDIDR=X")]}
def _flat():
    s = set(SCR) | set(DIVU) | set(HSC)
    for g in GROUPS.values(): s |= set(g)
    for c in THEMES.values():
        for g in c.values(): s |= set(g)
    return s
UNIV = sorted(_flat()); ALLK = UNIV