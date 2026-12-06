from engine.contract_intelligence_v33 import (
    _semantic_review, _calibrated_risk, _commercial_exposure,
    _cross_clause_analysis, build_executive_report,
)

def test_count_only_obligation_delta_is_not_material_deviation():
    row = {"comparison_performed": True, "comparison_signals": {
        "obligation_pattern_differs": True, "conditions_or_exceptions_differ": False,
        "time_or_money_values_differ": False, "party_reference_pattern_differs": True,
        "contract_obligation_signals": {"mandatory": 2, "permissive": 0, "prohibition": 0},
        "reference_obligation_signals": {"mandatory": 2, "permissive": 0, "prohibition": 0},
        "contract_parties_detected": ["OWNER", "CONTRACTOR"],
        "reference_parties_detected": ["OWNER", "CONTRACTOR"]}}
    result = _semantic_review(row)
    assert result["status"] == "WORDING_OR_STRUCTURE_ONLY"
    assert result["material_indicators"] == []

def test_normal_clause_does_not_become_high_from_wording_only_signals():
    risk = _calibrated_risk({"contract_topics": [], "segment_type": "CLAUSE"},
        {"material_indicators": [], "wording_or_structure_indicators": ["count differs"]})
    assert risk["risk_priority"] == "STANDARD"
    assert risk["risk_score"] == 5

def test_commercial_exposure_calculates_only_explicit_percentages():
    rows = [{"contract_clause": "8.5", "contract_document": "EPC.txt",
        "contract_controls": {"parameters": {"LD_CAP": ["10 percent"], "ADVANCE_PAYMENT": ["15 percent"]}},
        "contract_evidence": "Delay damages shall not exceed 10 percent."}]
    result = _commercial_exposure(rows, 100_000_000, "IDR")
    values = {item["control"]: item["indicative_amount"] for item in result["items"]}
    assert values["LD_CAP"] == 10_000_000
    assert values["ADVANCE_PAYMENT"] == 15_000_000

def test_cross_clause_engine_flags_interfaces_not_conflicts():
    rows = [
        {"contract_clause": "8.1", "contract_heading": "Extension of Time", "contract_evidence": "The Contractor may claim an extension of time for delay.", "contract_topics": ["TIME_AND_DELAY"]},
        {"contract_clause": "5.1", "contract_heading": "Payment", "contract_evidence": "The Owner shall pay certified invoices within 28 days.", "contract_topics": ["PAYMENT_AND_CASHFLOW"]}]
    issues = _cross_clause_analysis(rows)
    assert len(issues) == 1
    assert issues[0]["status"] == "INTERFACE_REVIEW_REQUIRED"
    assert issues[0]["not_a_conflict_finding"] is True

def test_executive_report_contains_caveat_and_management_actions():
    result = {"version": "3.3",
        "summary": {"contract_clause_count": 1, "reliable_mapping_count": 1, "high_risk_count": 0,
                    "material_deviation_review_count": 0, "cross_clause_issue_count": 0},
        "rows": [], "cross_clause_issues": [],
        "commercial_exposure": {"status": "CONTRACT_VALUE_REQUIRED", "currency": "IDR",
                                "contract_value": None, "items": []}}
    report = build_executive_report(result, "Test EPC")
    assert "Test EPC" in report
    assert "not legal advice" in report
    assert "Contract Manager" in report


def test_multiple_heuristic_signals_do_not_make_low_exposure_clause_high():
    risk = _calibrated_risk({"contract_topics": [], "segment_type": "CLAUSE"},
        {"material_indicators": ["number differs", "condition differs"], "wording_or_structure_indicators": []})
    assert risk["risk_priority"] == "MEDIUM"
    assert risk["risk_score"] == 55


def test_cross_clause_requires_distinct_topic_roles():
    rows = [
        {"contract_clause": "1.5", "contract_heading": "Interpretation",
         "contract_topics": ["TIME_AND_DELAY", "PAYMENT_AND_CASHFLOW"]},
        {"contract_clause": "5.1", "contract_heading": "Payment",
         "contract_topics": ["PAYMENT_AND_CASHFLOW"]},
    ]
    assert _cross_clause_analysis(rows) == []


def test_definition_and_governing_law_do_not_receive_operational_high_risk():
    from engine.contract_intelligence_v33 import _calibrated_risk
    for row in [
        {"contract_clause":"1.2","contract_heading":"Tanggal Penyelesaian","contract_evidence":"Tanggal Penyelesaian berarti tanggal seluruh pekerjaan selesai sesuai Klausul 10.","contract_topics":["TIME_AND_DELAY"],"segment_type":"CLAUSE"},
        {"contract_clause":"19.4","contract_heading":"Governing Law","contract_evidence":"Kontrak ini diatur dan ditafsirkan berdasarkan hukum Republik Indonesia.","contract_topics":[],"segment_type":"CLAUSE"},
        {"contract_clause":"1.5","contract_heading":"Interpretation","contract_evidence":"Judul klausul hanya untuk kemudahan dan tidak memengaruhi penafsiran. Kata tunggal mencakup jamak.","contract_topics":[],"segment_type":"CLAUSE"},
    ]:
        risk=_calibrated_risk(row,{"material_indicators":["heuristic signal"]})
        assert risk["risk_priority"] != "HIGH"

def test_cross_clause_excludes_definition_and_interpretation_pairs():
    from engine.contract_intelligence_v33 import _cross_clause_analysis
    rows=[
        {"contract_clause":"1.2","contract_heading":"Completion Date","contract_evidence":"Completion Date means the date of completion.","contract_topics":["TIME_AND_DELAY"]},
        {"contract_clause":"5.1","contract_heading":"Payment","contract_evidence":"The Owner shall pay each amount due under the Contract.","contract_topics":["PAYMENT_AND_CASHFLOW"]},
    ]
    assert _cross_clause_analysis(rows)==[]

def test_cross_clause_requires_direct_role_specific_text_in_both_clauses():
    from engine.contract_intelligence_v33 import _cross_clause_analysis
    rows=[
        {"contract_clause":"5.1","contract_heading":"Payment","contract_evidence":"The Owner shall pay certified invoices within 28 days.","contract_topics":["PAYMENT_AND_CASHFLOW"]},
        {"contract_clause":"8.4","contract_heading":"Extension of Time","contract_evidence":"The Contractor may claim an extension of time for delay caused by the Owner.","contract_topics":["TIME_AND_DELAY"]},
    ]
    issues=_cross_clause_analysis(rows)
    assert len(issues)==1
    assert issues[0]["issue"]=="TIME–PAYMENT INTERFACE"
