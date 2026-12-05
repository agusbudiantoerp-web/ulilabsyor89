from engine.fidic_screening import BOOKS, FidicScreeningEngine, detect_contract_family


def test_all_seven_requested_fidic_profiles_are_screened():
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
    assert len(report["book_results"]) == 7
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
