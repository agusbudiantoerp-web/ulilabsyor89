import pandas as pd
import pytest
from market_universe_registry import parse_idx_listed_equities, parse_nasdaq_directory, combine_universes

def test_idx_csv_parses_official_listing_columns():
    frame,meta=parse_idx_listed_equities(b"Kode,Nama Perusahaan,Tanggal Pencatatan,Papan Pencatatan\nBBCA,Bank Central Asia,2000-05-31,Utama\nBBRI,Bank Rakyat,2003-11-10,Utama\n")
    assert frame.symbol.tolist()==["BBCA","BBRI"]
    assert meta["record_count"]==2 and meta["sha256"]

def test_idx_rejects_missing_symbol_column():
    with pytest.raises(ValueError): parse_idx_listed_equities(b"Name,Exchange\nA,IDX\n")

def test_nasdaq_filters_test_and_etf_rows():
    a=b"Symbol|Security Name|Market Category|Test Issue|Financial Status|Round Lot Size|ETF|NextShares\nAAA|Alpha Inc|Q|N|N|100|N|N\nBAD|Test Co|Q|Y|N|100|N|N\nETF1|Fund|Q|N|N|100|Y|N\nFile Creation Time: 010120260000|||||||\n"
    b=b"ACT Symbol|Security Name|Exchange|CQS Symbol|ETF|Round Lot Size|Test Issue|NASDAQ Symbol\nBBB|Beta Inc|N|BBB|N|100|N|BBB\nWRT|Example Warrant|N|WRT|N|100|N|WRT\nFND|Fund|N|FND|Y|100|N|FND\n"
    frame,meta=parse_nasdaq_directory(a,b)
    assert set(frame.symbol)=={"AAA","BBB","WRT"}
    assert frame.set_index("symbol").loc["WRT","research_eligible"] == False
    assert frame.set_index("symbol").loc["BBB","research_eligible"] == True
    assert meta["record_count"]==3

def test_combine_universe_deduplicates_per_market():
    x=pd.DataFrame([{"symbol":"BBCA","market":"IDX","exchange":"IDX"},{"symbol":"BBCA","market":"IDX","exchange":"IDX"}])
    assert len(combine_universes(x))==1


def test_idx_semicolon_delimited_csv():
    frame, _ = parse_idx_listed_equities("Kode;Nama Perusahaan\nBBCA;Bank Central Asia\n".encode())
    assert frame.symbol.tolist()==["BBCA"]
