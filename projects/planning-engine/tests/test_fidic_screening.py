from engine.fidic_screening import BOOKS, FidicScreeningEngine, detect_contract_family, infer_reference_book


def test_all_eight_requested_fidic_profiles_are_screened():
    docs = [{
        "name": "sample-contract.txt",
        "priority": 10,
        "text": (
            "Design Build contract with Employer's Requirements, contractor design responsibility, "
            "time for completion, extension of time, variation, payment, performance test, "
            "claim, dispute and arbitration. The Engineer shall issue instructions."
        ),
    }]
    report = FidicScreeningEngine().screen(docs)
    assert len(report["book_results"]) == 8
    assert {item["code"] for item in report["book_results"]} == set(BOOKS)
    assert report["needs_human_review"] is True
    assert report["detected_family"]["code"] in BOOKS
    assert report["findings"]


def test_family_detection_handles_undetermined_contract():
    result = detect_contract_family("Perjanjian kerja sama umum tanpa indikator bentuk kontrak.")
    assert result["code"] == "UNDETERMINED"


def test_screening_rejects_empty_extracted_text():
    try:
        FidicScreeningEngine().screen([{"name": "scan.pdf", "text": "   "}])
    except ValueError as exc:
        assert "Teks tidak berhasil diekstrak" in str(exc)
    else:
        raise AssertionError("Expected a clear extraction error")



def test_uploaded_licensed_reference_can_flag_candidate_gap():
    contract = [{"name": "draft.txt", "priority": 10, "text": "Scope of work and lump sum payment terms."}]
    references = [{
        "name": "FIDIC_RED_reference.pdf",
        "book_code": "RED",
        "text": "Extension of time, variation, Engineer determination and interim payment.",
    }]
    report = FidicScreeningEngine().screen(contract, references)
    red = next(item for item in report["book_results"] if item["code"] == "RED")
    assert red["reference_loaded"] is True
    assert any(item["status"] == "CONTRACT_REFERENCE_GAP_CANDIDATE" for item in report["findings"])


def test_gold_book_dbo_profile_and_operation_period_are_screened():
    docs = [{
        "name": "dbo-contract.txt",
        "priority": 10,
        "text": (
            "FIDIC Gold Book Design Build Operate agreement. Contractor design responsibility, "
            "Employer's Requirements, operation period, operation and maintenance, operational "
            "performance, testing, payment, claims and termination."
        ),
    }]
    report = FidicScreeningEngine().screen(docs)
    gold = next(item for item in report["book_results"] if item["code"] == "GOLD")
    assert gold["name"] == "FIDIC Gold Book"
    operation = next(item for item in gold["checks"] if item["domain"] == "operation_services")
    assert operation["status"] == "EVIDENCE_FOUND"
    assert report["detected_family"]["code"] == "GOLD"


def test_gold_book_reference_filename_is_detected():
    assert infer_reference_book("FIDIC_GOLD_2008.pdf") == "GOLD"
