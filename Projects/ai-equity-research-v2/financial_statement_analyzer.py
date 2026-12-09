"""Bilingual, provenance-first PDF financial statement extraction.

The parser is deliberately deterministic: every extracted value retains its page
and source line, and no OCR/text candidate is promoted to verified accounting data.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from io import BytesIO
import re
from typing import Any

from pypdf import PdfReader

MAX_PDF_BYTES = 30 * 1024 * 1024
MAX_PAGES = 1500
MAX_OCR_PAGES = 1500
MAX_OCR_BATCH_PAGES = 5

# English and Indonesian labels. Specific labels are ordered before broad labels.
FIELD_LABELS: dict[str, tuple[str, ...]] = {
    "revenue": ("total revenue", "net revenue", "revenue", "sales revenue", "pendapatan usaha", "pendapatan", "penjualan bersih", "penjualan"),
    "cost_of_revenue": ("cost of revenue", "cost of goods sold", "cost of sales", "beban pokok pendapatan", "beban pokok penjualan", "harga pokok penjualan"),
    "gross_profit": ("gross profit", "laba bruto", "laba kotor"),
    "operating_income": ("operating income", "income from operations", "operating profit", "laba usaha", "laba operasi"),
    "operating_expenses": ("total operating expenses", "operating expenses", "beban usaha", "beban operasional"),
    "finance_costs": ("finance costs", "finance cost", "interest expense", "beban keuangan", "beban bunga"),
    "pretax_income": ("income before tax", "profit before tax", "earnings before tax", "laba sebelum pajak", "laba sebelum beban pajak"),
    "income_tax": ("income tax expense", "tax expense", "beban pajak penghasilan", "beban pajak"),
    "net_income": ("net income", "net profit", "profit for the year", "profit for the period", "laba tahun berjalan", "laba periode berjalan", "laba bersih"),
    "eps": ("basic earnings per share", "earnings per share", "diluted earnings per share", "laba per saham dasar", "laba per saham"),
    "cash_and_equivalents": ("cash and cash equivalents", "cash equivalents", "kas dan setara kas"),
    "receivables": ("trade and other receivables", "accounts receivable", "trade receivables", "piutang usaha", "piutang"),
    "inventories": ("inventories", "persediaan"),
    "current_assets": ("total current assets", "current assets", "aset lancar"),
    "total_assets": ("total assets", "total aset"),
    "current_liabilities": ("total current liabilities", "current liabilities", "liabilitas jangka pendek", "utang lancar"),
    "total_liabilities": ("total liabilities", "total liabilitas", "total kewajiban"),
    "total_equity": ("total equity", "total shareholders' equity", "total stockholders' equity", "total ekuitas", "jumlah ekuitas"),
    "total_liabilities_equity": ("total liabilities and equity", "total liabilities and shareholders' equity", "total liabilitas dan ekuitas", "jumlah liabilitas dan ekuitas"),
    "operating_cash_flow": ("net cash from operating activities", "cash flows from operating activities", "operating cash flow", "arus kas bersih dari aktivitas operasi", "arus kas dari aktivitas operasi"),
    "investing_cash_flow": ("net cash from investing activities", "cash flows from investing activities", "arus kas bersih dari aktivitas investasi", "arus kas dari aktivitas investasi"),
    "financing_cash_flow": ("net cash from financing activities", "cash flows from financing activities", "arus kas bersih dari aktivitas pendanaan", "arus kas dari aktivitas pendanaan"),
    "capital_expenditure": ("capital expenditures", "purchase of property plant and equipment", "payments for purchase of fixed assets", "perolehan aset tetap", "pembelian aset tetap"),
    "depreciation_amortization": ("depreciation and amortization", "depreciation expense", "penyusutan dan amortisasi", "beban penyusutan"),
}

FIELD_LABELS = {
    key: tuple(sorted(labels, key=len, reverse=True))
    for key, labels in FIELD_LABELS.items()
}
DISPLAY_NAMES = {
    "revenue": "Revenue / Pendapatan", "cost_of_revenue": "Cost of Revenue / Beban Pokok",
    "gross_profit": "Gross Profit / Laba Kotor", "operating_income": "Operating Income / Laba Usaha",
    "operating_expenses": "Operating Expenses / Beban Usaha", "finance_costs": "Finance Costs / Beban Keuangan",
    "pretax_income": "Pretax Income / Laba Sebelum Pajak", "income_tax": "Income Tax / Beban Pajak",
    "net_income": "Net Income / Laba Bersih", "eps": "EPS / Laba per Saham",
    "cash_and_equivalents": "Cash & Equivalents / Kas", "receivables": "Receivables / Piutang",
    "inventories": "Inventories / Persediaan", "current_assets": "Current Assets / Aset Lancar",
    "total_assets": "Total Assets / Total Aset", "current_liabilities": "Current Liabilities / Liabilitas Lancar",
    "total_liabilities": "Total Liabilities / Total Liabilitas", "total_equity": "Total Equity / Total Ekuitas",
    "total_liabilities_equity": "Liabilities + Equity / Liabilitas + Ekuitas",
    "operating_cash_flow": "Operating Cash Flow / Arus Kas Operasi",
    "investing_cash_flow": "Investing Cash Flow / Arus Kas Investasi",
    "financing_cash_flow": "Financing Cash Flow / Arus Kas Pendanaan",
    "capital_expenditure": "Capital Expenditure / Belanja Modal",
    "depreciation_amortization": "Depreciation & Amortization / Penyusutan",
}

_NUM = re.compile(r"(?<![A-Za-z])\(?-?\s*\d[\d., ]*(?:\s*\))?(?![A-Za-z])")
_SKIP_CONTEXT = ("per share", "per saham", "weighted average", "rata-rata tertimbang", "percentage", "persentase")

_UNIT_SCALE_PATTERNS = (
    (("trillion", "trillions", "triliun"), 1_000_000_000_000),
    (("billion", "billions", "miliar", "milyar"), 1_000_000_000),
    (("million", "millions", "juta"), 1_000_000),
    (("thousand", "thousands", "ribu"), 1_000),
    (("unit", "units", "satuan"), 1),
)


def _unit_scale(unit: str) -> tuple[int | None, str]:
    """Return a scale only for explicit, unambiguous statement-unit labels."""
    normal = _normalise_line(str(unit or ""))
    if not normal or normal in ("as stated in report", "other / not stated"):
        return None, "NOT NORMALIZED — unit not explicitly stated"
    matches = [
        scale
        for terms, scale in _UNIT_SCALE_PATTERNS
        if any(re.search(r"\b" + re.escape(term) + r"\b", normal) for term in terms)
    ]
    if len(set(matches)) != 1:
        return None, "NOT NORMALIZED — unit ambiguous or unsupported"
    return matches[0], "NORMALIZED — reported scale only; currency not converted"


@dataclass
class ExtractedValue:
    field: str
    label: str
    value: float
    page: int
    source_line: str
    confidence: str = "REVIEW"
    extraction_method: str = "PDF text / label match"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _number(token: str) -> float | None:
    raw = token.strip().replace(" ", "")
    negative = raw.startswith("(") and raw.endswith(")")
    raw = raw.strip("()").replace("+", "")
    if not raw:
        return None
    # Financial PDFs commonly use either 1,234.56 or 1.234,56.
    if "," in raw and "." in raw:
        if raw.rfind(",") > raw.rfind("."):
            raw = raw.replace(".", "").replace(",", ".")
        else:
            raw = raw.replace(",", "")
    elif "," in raw:
        tail = raw.rsplit(",", 1)[-1]
        raw = raw.replace(",", ".") if len(tail) in (1, 2) else raw.replace(",", "")
    elif "." in raw:
        parts = raw.split(".")
        if len(parts) > 2:
            raw = "".join(parts[:-1]) + "." + parts[-1] if len(parts[-1]) in (1, 2) else "".join(parts)
        elif len(parts[-1]) == 3:
            raw = "".join(parts)
    try:
        value = float(raw)
    except ValueError:
        return None
    return -value if negative else value


def _normalise_line(line: str) -> str:
    return re.sub(r"\s+", " ", line).strip().lower().replace("’", "'")


def _match_field(line: str) -> str | None:
    """Match the most specific accounting label before any contained phrase."""
    normal = _normalise_line(line)
    candidates = sorted(
        (
            (label, field)
            for field, labels in FIELD_LABELS.items()
            for label in labels
        ),
        key=lambda item: len(item[0]),
        reverse=True,
    )
    for label, field in candidates:
        if re.search(r"\b" + re.escape(label) + r"\b", normal):
            return field
    return None
def _extract_page_values(text: str, page_number: int, method: str) -> list[ExtractedValue]:
    lines = [re.sub(r"\s+", " ", item).strip(" |\t") for item in text.splitlines()]
    output: list[ExtractedValue] = []
    for index, line in enumerate(lines):
        if not line or len(line) > 350:
            continue
        field = _match_field(line)
        if not field:
            continue
        context = _normalise_line(line)
        if any(skip in context for skip in _SKIP_CONTEXT) and field not in ("eps",):
            continue
        # A label-only row may have its numeric cells on the next line(s).
        candidates = [line]
        if not _NUM.search(line):
            candidates.extend(lines[index + 1:index + 3])
        numbers: list[float] = []
        for candidate in candidates:
            for match in _NUM.finditer(candidate):
                value = _number(match.group(0))
                if value is not None:
                    numbers.append(value)
            if numbers:
                break
        if not numbers:
            continue
        # First numeric column is the latest/current period in common issuer layouts.
        output.append(ExtractedValue(
            field=field, label=DISPLAY_NAMES[field], value=numbers[0],
            page=page_number, source_line=line[:350],
            confidence="REVIEW" if method.startswith("OCR") else "CANDIDATE",
            extraction_method=method,
        ))
    return output


def _ocr_pages(pdf_bytes: bytes, page_numbers: list[int]) -> dict[int, str]:
    """OCR selected pages in small batches to keep memory bounded for large PDFs."""
    if not page_numbers:
        return {}
    try:
        from pdf2image import convert_from_bytes
        import pytesseract
    except Exception:
        return {}

    selected = sorted(set(int(number) for number in page_numbers if int(number) > 0))
    batches: list[list[int]] = []
    for page_number in selected:
        if (
            not batches
            or page_number != batches[-1][-1] + 1
            or len(batches[-1]) >= MAX_OCR_BATCH_PAGES
        ):
            batches.append([page_number])
        else:
            batches[-1].append(page_number)

    result: dict[int, str] = {}
    for batch in batches:
        first, last = batch[0], batch[-1]
        images = []
        try:
            images = convert_from_bytes(
                pdf_bytes, dpi=180, first_page=first, last_page=last,
                fmt="png", thread_count=1,
            )
            for offset, page_number in enumerate(batch):
                if offset < len(images):
                    result[page_number] = pytesseract.image_to_string(
                        images[offset], lang="eng+ind"
                    )
        except Exception:
            # Keep successful pages from earlier batches; a failed batch must
            # not discard the text already extracted from the rest of the PDF.
            continue
        finally:
            for image in images:
                try:
                    image.close()
                except Exception:
                    pass
    return result


def extract_financial_statements_pdf(
    pdf_bytes: bytes,
    *,
    company: str = "",
    ticker: str = "",
    market: str = "IDX",
    reporting_period: str = "",
    currency: str = "",
    unit: str = "As stated in report",
    consolidated: bool = True,
    enable_ocr: bool = True,
) -> dict[str, Any]:
    """Extract bilingual statement line items with page-level source evidence."""
    if not isinstance(pdf_bytes, (bytes, bytearray)) or not pdf_bytes:
        raise ValueError("PDF kosong atau tidak valid.")
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise ValueError("Ukuran PDF melebihi batas 30 MB.")
    if not bytes(pdf_bytes).startswith(b"%PDF"):
        raise ValueError("File bukan PDF yang valid.")
    try:
        reader = PdfReader(BytesIO(bytes(pdf_bytes)))
        if reader.is_encrypted:
            raise ValueError("PDF terenkripsi; unggah salinan yang dapat dibaca.")
        if len(reader.pages) > MAX_PAGES:
            raise ValueError(f"PDF melebihi batas {MAX_PAGES} halaman.")
        page_text: dict[int, str] = {}
        for number, page in enumerate(reader.pages, start=1):
            try:
                page_text[number] = page.extract_text() or ""
            except Exception:
                page_text[number] = ""
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"PDF tidak dapat dibaca: {type(exc).__name__}.") from exc

    methods: dict[int, str] = {number: "PDF text / label match" for number in page_text}
    empty_pages = [number for number, text in page_text.items() if len(text.strip()) < 20]
    ocr_targets = empty_pages[:MAX_OCR_PAGES] if enable_ocr else []
    if ocr_targets:
        ocr_text = _ocr_pages(bytes(pdf_bytes), ocr_targets)
        for number, text in ocr_text.items():
            if text.strip():
                page_text[number] = text
                methods[number] = "OCR Tesseract eng+ind; analyst review required"

    scale_multiplier, scale_status = _unit_scale(unit)
    extracted: dict[str, ExtractedValue] = {}
    for number, text in page_text.items():
        for item in _extract_page_values(text, number, methods[number]):
            current = extracted.get(item.field)
            if current is None or (item.confidence != "REVIEW" and current.confidence == "REVIEW"):
                extracted[item.field] = item

    # Preserve the extracted number unchanged. A second value is provided only
    # when the user supplied an explicit, recognized scale in the UI.
    metrics_output: dict[str, dict[str, Any]] = {}
    for key, item in extracted.items():
        item_dict = item.to_dict()
        item_dict["reported_value"] = item.value
        item_dict["normalized_value"] = (
            item.value * scale_multiplier if scale_multiplier is not None else None
        )
        item_dict["normalization_status"] = scale_status
        metrics_output[key] = item_dict

    required_groups = {
        "income_statement": ("revenue", "net_income"),
        "balance_sheet": ("total_assets", "total_liabilities", "total_equity"),
        "cash_flow": ("operating_cash_flow", "investing_cash_flow", "financing_cash_flow"),
    }
    group_status = {
        group: ("AVAILABLE" if all(key in extracted for key in fields) else "INCOMPLETE")
        for group, fields in required_groups.items()
    }
    missing = [key for key in DISPLAY_NAMES if key not in extracted]
    return {
        "company": company.strip(), "ticker": ticker.strip().upper(),
        "market": market, "reporting_period": reporting_period,
        "currency": currency, "unit": unit,
        "consolidated": bool(consolidated),
        "document_sha256": sha256(bytes(pdf_bytes)).hexdigest(),
        "page_count": len(reader.pages),
        "pages_read": len(page_text),
        "extraction_method": "PDF text and optional OCR",
        "metrics": metrics_output,
        "unit_scale_multiplier": scale_multiplier,
        "unit_normalization_status": scale_status,
        "missing_fields": missing,
        "statement_status": group_status,
        "status": "REVIEW REQUIRED" if extracted else "INSUFFICIENT DATA",
        "analyst_review_required": True,
        "notes": [
            "All extracted values are candidates. Verify the source page, reporting column, accounting basis, currency and scale.",
            "The parser maps recognized English and Indonesian labels; issuer-specific layouts and footnotes may require manual mapping.",
            "A blank or unrecognized field is not interpreted as zero.",
            "OCR output is lower confidence and must be checked against the original page image.",
        ],
    }


def analyze_financial_statements(result: dict[str, Any]) -> dict[str, Any]:
    """Calculate transparent ratios only when the required extracted inputs exist."""
    metrics = result.get("metrics") or {}
    values = {key: item.get("value") for key, item in metrics.items()}
    def ratio(numerator: str, denominator: str, scale: float = 100.0) -> float | None:
        a, b = values.get(numerator), values.get(denominator)
        if a is None or b in (None, 0):
            return None
        return round(float(a) / float(b) * scale, 4)

    revenue, gross, operating = values.get("revenue"), values.get("gross_profit"), values.get("operating_income")
    net_income, assets, equity = values.get("net_income"), values.get("total_assets"), values.get("total_equity")
    liabilities, current_assets = values.get("total_liabilities"), values.get("current_assets")
    current_liabilities = values.get("current_liabilities")
    ocf, capex = values.get("operating_cash_flow"), values.get("capital_expenditure")
    fcf = (ocf - abs(capex)) if ocf is not None and capex is not None else None

    checks: list[dict[str, Any]] = []
    if assets is not None and liabilities is not None and equity is not None:
        difference = float(assets) - float(liabilities) - float(equity)
        tolerance = max(abs(float(assets)) * 0.01, 1.0)
        checks.append({
            "check": "Assets = Liabilities + Equity",
            "difference": round(difference, 4),
            "status": "PASS" if abs(difference) <= tolerance else "REVIEW REQUIRED",
            "tolerance": round(tolerance, 4),
        })
    if values.get("total_liabilities_equity") is not None and assets is not None:
        difference = float(assets) - float(values["total_liabilities_equity"])
        checks.append({
            "check": "Assets = Reported Liabilities + Equity",
            "difference": round(difference, 4),
            "status": "PASS" if abs(difference) <= max(abs(float(assets)) * 0.01, 1.0) else "REVIEW REQUIRED",
        })

    ratios = {
        "Gross margin (%)": round(float(gross) / float(revenue) * 100, 4) if gross is not None and revenue not in (None, 0) else None,
        "Operating margin (%)": round(float(operating) / float(revenue) * 100, 4) if operating is not None and revenue not in (None, 0) else None,
        "Net margin (%)": ratio("net_income", "revenue"),
        "ROA (%)": ratio("net_income", "total_assets"),
        "ROE (%)": ratio("net_income", "total_equity"),
        "Debt to equity (x)": ratio("total_liabilities", "total_equity", 1.0),
        "Current ratio (x)": ratio("current_assets", "current_liabilities", 1.0),
        "Operating cash flow / Net income (x)": ratio("operating_cash_flow", "net_income", 1.0),
        "Free cash flow": round(float(fcf), 4) if fcf is not None else None,
    }
    return {
        "ratios": ratios, "accounting_checks": checks,
        "status": "REVIEW REQUIRED",
        "limitations": [
            "ROA and ROE use reported period-end assets/equity when average balances are unavailable.",
            "FCF is operating cash flow less absolute capital expenditure when both are extracted.",
            "Bank and insurer financial statements require sector-specific interpretation; generic corporate ratios are not a substitute for RIM or regulatory analysis.",
            "Ratios inherit the source statement currency and unit. Do not compare across issuers until units and periods are normalized.",
        ],
    }
