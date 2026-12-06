from engine.contract_intelligence import analyse_contract, segment_documents, flatten_candidate_rows


def test_layer_one_preserves_clause_numbers_and_page_ranges():
    docs = [{
        "name": "contract.pdf",
        "pages": [
            {"page": 4, "text": "1 GENERAL PROVISIONS\n1.1 Definitions\nThe Employer means the project owner under this Contract."},
            {"page": 5, "text": "The Contractor shall perform the Works in accordance with the Contract.\n1.2 Interpretation\nWords in singular include plural and vice versa."},
            {"page": 6, "text": "2 THE EMPLOYER\n2.1 Right of access\nThe Employer shall provide access to the Site within the agreed period."},
        ],
    }]
    clauses = segment_documents(docs)
    assert any(c["clause"] == "1.1" and c["page"] == 4 and c["end_page"] == 5 for c in clauses)
    assert any(c["clause"] == "1.2" for c in clauses)
    assert any(c["clause"] == "2.1" and c["page"] == 6 for c in clauses)


def test_layer_two_returns_multiple_evidence_linked_candidates_and_signals():
    contract = [{
        "name": "EPC Contract.txt",
        "text": (
            "Clause 8.3 Extension of Time\n"
            "The Contractor shall notify the Employer within 14 days of the delaying event and may request an extension of time.\n"
            "Clause 8.4 Delay Damages\n"
            "The Contractor shall pay delay damages at 0.1 percent per day, subject to a maximum of 10 percent of the Contract Price."
        ),
    }]
    reference = [{
        "name": "FIDIC Silver Book licensed.txt",
        "text": (
            "Sub-Clause 8.5 Extension of Time for Completion\n"
            "The Contractor shall be entitled to an extension of time subject to notice and supporting particulars.\n"
            "Sub-Clause 8.7 Delay Damages\n"
            "If the Contractor fails to comply with the Time for Completion, delay damages shall be paid at the rate stated in the Contract Data."
        ),
    }]
    result = analyse_contract(contract, reference, top_k=5)
    assert result["summary"]["contract_clause_count"] == 2
    assert all(len(row["top_reference_candidates"]) == 2 for row in result["rows"])
    assert all(row["top_reference_candidates"][0]["reference_document"] == "FIDIC Silver Book licensed.txt" for row in result["rows"])
    assert "comparison_signals" in result["rows"][0]
    assert result["needs_human_review"] is True
    assert len(flatten_candidate_rows(result)) == 4


def test_weak_retrieval_is_not_labelled_as_missing_clause():
    result = analyse_contract(
        [{"name": "C.txt", "text": "Clause 9.1 Warranty\nThe Supplier shall repair defects in the equipment for twelve months after delivery."}],
        [{"name": "R.txt", "text": "Clause 1 Payment\nThe Employer shall pay a valid invoice within thirty days after receipt."}],
        top_k=3,
        min_candidate_score=0.99,
    )
    assert result["rows"][0]["mapping_status"] == "NO_STRONG_CANDIDATE_REVIEW"
    assert any("bukan bukti klausul hilang" in warning.lower() for warning in result["warnings"])


def test_risk_is_explainable_and_separate_from_similarity():
    result = analyse_contract(
        [{"name": "C.txt", "text": "Clause 15.1 Limitation of Liability\nThe Contractor shall be liable for direct loss, except where the cap does not apply."}],
        [{"name": "R.txt", "text": "Clause 1 General\nThe parties shall cooperate in good faith."}],
    )
    row = result["rows"][0]
    assert row["risk_priority"] in {"HIGH", "MEDIUM", "STANDARD"}
    assert isinstance(row["risk_score"], int)
    assert row["risk_reasons"]
    assert "best_lexical_similarity" in row
