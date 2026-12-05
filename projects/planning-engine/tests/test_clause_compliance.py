from engine.clause_compliance import compare_clauses, segment_clauses

def test_segments_numbered_clauses_and_preserves_pdf_page():
    docs = [{"name": "contract.pdf", "pages": [
        {"page": 3, "text": "Clause 1.1 Scope\nThe contractor shall design and construct the complete facility."},
        {"page": 4, "text": "Clause 2.1 Time for Completion\nThe contractor shall complete the works within 365 days."},
    ]}]
    clauses = segment_clauses(docs)
    assert len(clauses) == 2
    assert clauses[0]["page"] == 3
    assert clauses[1]["clause"].lower().startswith("clause 2.1")

def test_clause_comparison_returns_traceable_review_rows():
    contract = [{"name": "Contract.txt", "text":
        "Clause 1.1 Scope\nThe contractor shall design and construct the complete processing plant and associated facilities.\n"
        "Clause 2.1 Time for Completion\nThe contractor shall finish the works within 365 calendar days from commencement."}]
    reference = [{"name": "FIDIC_GOLD_licensed.txt", "text":
        "Clause 1 Scope of Works\nThe contractor shall design, build and operate the facility in accordance with the employer requirements.\n"
        "Clause 8 Time for Completion\nThe contractor shall complete the works within the time stated in the contract data."}]
    result = compare_clauses(contract, reference)
    assert result["contract_clause_count"] == 2
    assert result["reference_clause_count"] == 2
    assert len(result["rows"]) == 2
    assert result["rows"][0]["reference_document"] == "FIDIC_GOLD_licensed.txt"
    assert "review_status" in result["rows"][0]
    assert result["needs_human_review"] is True

def test_no_close_match_is_explicitly_not_a_missing_clause_conclusion():
    result = compare_clauses(
        [{"name": "C.txt", "text": "Clause 9.1 Warranty\nThe supplier warrants the equipment against manufacturing defects for twelve months."}],
        [{"name": "R.txt", "text": "Clause 1 Payment\nThe employer shall pay the contractor after receipt of a valid invoice."}],
        high_threshold=0.8, partial_threshold=0.5,
    )
    assert result["rows"][0]["review_status"] == "NO_CLOSE_MATCH_REVIEW"
    assert "not prove" in result["limitations"][1].lower()
