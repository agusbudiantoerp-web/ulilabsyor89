from engine.contract_intelligence import analyse_contract, segment_documents, flatten_candidate_rows


def test_layer_one_preserves_clause_numbers_and_page_ranges():
    docs = [{"name": "contract.pdf", "pages": [
        {"page": 4, "text": "1 GENERAL PROVISIONS\n1.1 Definitions\nThe Employer means the project owner under this Contract."},
        {"page": 5, "text": "The Contractor shall perform the Works in accordance with the Contract.\n1.2 Interpretation\nWords in singular include plural and vice versa."},
        {"page": 6, "text": "2 THE EMPLOYER\n2.1 Right of access\nThe Employer shall provide access to the Site within the agreed period."},
    ]}]
    clauses = segment_documents(docs)
    assert any(c["clause"] == "1.1" and c["page"] == 4 and c["end_page"] == 5 for c in clauses)
    assert any(c["clause"] == "1.2" for c in clauses)
    assert any(c["clause"] == "2.1" and c["page"] == 6 for c in clauses)


def test_retrieval_candidates_are_evidence_linked_and_mapping_is_separate():
    contract = [{"name": "EPC Contract.txt", "text": (
        "Clause 8.3 Extension of Time\nThe Contractor shall notify the Employer within 14 days of the delaying event and may request an extension of time.\n"
        "Clause 8.4 Delay Damages\nThe Contractor shall pay delay damages at 0.1 percent per day, subject to a maximum of 10 percent of the Contract Price."
    )}]
    reference = [{"name": "FIDIC licensed.txt", "text": (
        "Sub-Clause 8.5 Extension of Time for Completion\nThe Contractor shall be entitled to an extension of time subject to notice and supporting particulars.\n"
        "Sub-Clause 8.7 Delay Damages\nIf the Contractor fails to comply with the Time for Completion, delay damages shall be paid at the rate stated in the Contract Data."
    )}]
    result = analyse_contract(contract, reference, top_k=5, min_candidate_score=0.15)
    assert result["summary"]["contract_clause_count"] == 2
    assert all(row["top_reference_candidates"] for row in result["rows"])
    assert all(row["mapping_confidence"] in {"LOW", "MEDIUM", "HIGH"} for row in result["rows"])
    assert len(flatten_candidate_rows(result)) == 4
    assert any(row["comparison_performed"] for row in result["rows"])


def test_low_mapping_confidence_does_not_create_deviation_or_raise_risk():
    result = analyse_contract(
        [{"name": "C.txt", "text": "Clause 9.1 Warranty\nThe Supplier shall repair defects in the equipment for twelve months after delivery."}],
        [{"name": "R.txt", "text": "Clause 1 Payment\nThe Employer shall pay a valid invoice within thirty days after receipt."}],
        top_k=3, min_candidate_score=0.99,
    )
    row = result["rows"][0]
    assert row["mapping_status"] == "NO_RELIABLE_REFERENCE_MAPPING"
    assert row["comparison_signals"] == {}
    assert row["comparison_performed"] is False
    assert row["deviation_indicator_score"] == 0
    assert row["risk_basis"] == "INHERENT_TOPIC_ONLY"


def test_definition_clause_is_not_high_risk_by_default():
    result = analyse_contract(
        [{"name": "C.txt", "text": "Clause 1.1 Definitions\nThe Commencement Date means the date stated in the Contract Agreement."}],
        [{"name": "R.txt", "text": "Clause 1.1 Definitions\nThe Commencement Date means the date stated in the Contract Data."}],
    )
    row = result["rows"][0]
    assert row["risk_priority"] != "HIGH"
    assert row["inherent_risk_score"] <= 10


def test_liability_clause_can_have_material_inherent_risk_without_mapping():
    result = analyse_contract(
        [{"name": "C.txt", "text": "Clause 15.1 Limitation of Liability\nThe Contractor liability cap shall be 100 percent of the Contract Price."}],
        [{"name": "R.txt", "text": "Clause 1 General\nThe parties shall cooperate in good faith."}],
    )
    row = result["rows"][0]
    assert row["inherent_risk_score"] >= 35
    assert row["mapping_confidence"] == "LOW"
    assert row["comparison_performed"] is False


def test_unnumbered_intro_is_classified_as_preamble_and_not_scored_as_clause():
    clauses = segment_documents([{"name": "C.txt", "text":
        "This agreement is made by and between the Employer and Contractor for the project.\n"
        "Clause 1.1 Definitions\nThe Commencement Date means the date stated in the Contract."}])
    preamble = next(c for c in clauses if c["segment_type"] == "PREAMBLE")
    assert preamble["clause"].startswith("UNNUMBERED-")
    result = analyse_contract(
        [{"name": "C.txt", "text": "This agreement is made by and between the Employer and Contractor for the project.\nClause 1.1 Definitions\nThe Commencement Date means the date stated in the Contract."}],
        [{"name": "R.txt", "text": "Clause 1.1 Definitions\nThe Commencement Date means the date stated in the Contract Data."}],
    )
    intro = next(r for r in result["rows"] if r["segment_type"] == "PREAMBLE")
    assert intro["inherent_risk_score"] == 0
    assert intro["comparison_performed"] is False


def test_v32_extracts_notice_payment_ld_and_defects_controls():
    from engine.contract_intelligence import _extract_contract_controls
    controls = _extract_contract_controls(
        "The Contractor shall notify the Employer within 14 days of the event. "
        "The Employer shall pay invoices within 30 days. "
        "Delay damages are 0.1 percent per day and shall not exceed 10 percent. "
        "The defects notification period is 24 months."
    )
    assert controls["parameters"]["NOTICE_PERIOD"] == ["14 days"]
    assert controls["parameters"]["PAYMENT_PERIOD"] == ["30 days"]
    assert controls["parameters"]["LD_RATE"] == ["0.1 percent day"]
    assert controls["parameters"]["LD_CAP"] == ["10 percent"]
    assert controls["parameters"]["DEFECTS_PERIOD"] == ["24 months"]
    assert controls["obligation_evidence"]
    assert "CONTRACTOR" in controls["parties_detected"]


def test_v32_does_not_infer_missing_values_as_zero_or_deviation():
    from engine.contract_intelligence import _extract_contract_controls, _parameter_differences
    empty = _extract_contract_controls("The parties shall cooperate in good faith.")
    other = _extract_contract_controls("The parties shall cooperate in good faith.")
    assert empty["parameters"] == {}
    assert empty["parameter_extraction_status"] == "NO_CONFIDENT_VALUE_DETECTED"
    assert _parameter_differences(empty, other) == []


def test_v32_structured_differences_only_when_reliable_mapping_exists():
    contract = [{"name": "C.txt", "text":
        "Clause 8.3 Extension of Time\nThe Contractor shall notify the Employer within 14 days of delay and request extension of time."}]
    reference = [{"name": "R.txt", "text":
        "Sub-Clause 8.5 Extension of Time\nThe Contractor shall notify the Employer within 28 days of delay and request extension of time."}]
    result = analyse_contract(contract, reference, min_candidate_score=0.0)
    row = result["rows"][0]
    assert row["contract_controls"]["parameters"]["NOTICE_PERIOD"] == ["14 days"]
    if row["comparison_performed"]:
        assert row["structured_control_differences"]
    else:
        assert row["structured_control_differences"] == []
