"""End-to-end TSFA cloud dataset service: private S3 object + RLS manifest/head."""
from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
import os
import sys
from pathlib import Path

import pandas as pd

_TSFA_ENGINE_DIR = Path(__file__).resolve().parents[1] / "time-series"
if _TSFA_ENGINE_DIR.is_dir() and str(_TSFA_ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(_TSFA_ENGINE_DIR))

from tsfa_object_storage import (
    NeonS3TSFAObjectStore,
    TSFAObjectManifest,
    TSFAObjectRepository,
    build_tsfa_manifest,
    owner_fingerprint,
)
from tsfa_manifest_repository import TSFAManifestRepository


class TSFACloudDatasetService:
    def __init__(self, authenticated_principal: str, *, store=None, manifests=None):
        bucket = os.environ.get("TSFA_OBJECT_STORAGE_BUCKET", "").strip()
        if store is None:
            if not bucket:
                raise RuntimeError("TSFA_OBJECT_STORAGE_BUCKET belum dikonfigurasi.")
            store = NeonS3TSFAObjectStore(bucket)
        self._principal = str(authenticated_principal)
        self._owner_fingerprint = owner_fingerprint(authenticated_principal)
        self.objects = TSFAObjectRepository(
            store, authenticated_principal=authenticated_principal
        )
        self.manifests = manifests or TSFAManifestRepository(authenticated_principal)

    @staticmethod
    def _manifest_from_row(row: dict) -> TSFAObjectManifest:
        created = row["created_at"]
        if hasattr(created, "isoformat"):
            created = created.isoformat()
        return TSFAObjectManifest(
            owner_fingerprint=str(row["object_key"]).split("/owners/", 1)[1].split("/", 1)[0],
            market=str(row["object_key"]).split("/datasets/", 1)[1].split("/", 1)[0],
            ticker=str(row["object_key"]).split("/datasets/", 1)[1].split("/", 2)[1],
            content_sha256=row["content_sha256"],
            byte_length=int(row["byte_length"]),
            content_type=row["content_type"],
            created_at=created,
            schema_version=str(row["schema_version"]),
        )

    @staticmethod
    def _validate_csv(content: bytes) -> dict:
        if not isinstance(content, bytes) or not content:
            raise ValueError("File CSV kosong atau tidak valid.")
        try:
            frame = pd.read_csv(BytesIO(content), index_col=0, parse_dates=True)
        except Exception as exc:
            raise ValueError("CSV TSFA tidak dapat dibaca.") from exc
        from tsfa_storage_engine import TSFAStorageEngine
        validation = TSFAStorageEngine.validate_market_data(
            TSFAStorageEngine.__new__(TSFAStorageEngine), frame
        )
        if not validation["valid"]:
            raise ValueError("CSV TSFA gagal validasi: " + "; ".join(validation["errors"]))
        return {
            "row_count": int(len(validation["data"])),
            "date_start": str(validation["data"].index.min()),
            "date_end": str(validation["data"].index.max()),
            "validation_status": validation["status"],
            "validation_warnings": validation["warnings"],
        }

    def save_csv(self, *, market: str, ticker: str, content: bytes, filename: str) -> dict:
        validation = self._validate_csv(content)
        now = datetime.now(timezone.utc)
        created_at = now.isoformat()
        manifest = build_tsfa_manifest(
            authenticated_principal=self._principal,
            market=market,
            ticker=ticker,
            content=content,
            content_type="text/csv",
            created_at=created_at,
        )
        version_id = "V" + now.strftime("%Y%m%d%H%M%S%f")
        key = (
            f"tsfa/v{manifest.schema_version}/owners/{manifest.owner_fingerprint}"
            f"/datasets/{manifest.market}/{manifest.ticker}/{manifest.content_sha256}.csv"
        )
        self.objects.save(manifest, content)
        self.manifests.publish(
            manifest, key, version_id,
            {
                **validation,
                "source": "user_upload",
                "filename": str(filename or "")[:255],
                "review_status": "REVIEW_REQUIRED",
            },
        )
        return {"status": "SAVED", "version_id": version_id, "object_key": key, **validation}

    def _load_row(self, row: dict) -> bytes:
        manifest = self._manifest_from_row(row)
        return self.objects.load(manifest)

    def load_active(self, market: str, ticker: str) -> tuple[dict, bytes] | None:
        row = self.manifests.get_active(market, ticker)
        if not row:
            return None
        return row, self._load_row(row)

    def list_versions(self, market: str, ticker: str) -> list[dict]:
        return self.manifests.list_versions(market, ticker)

    def reconcile(self, market: str, ticker: str) -> dict:
        """Read-only comparison of tenant-scoped object keys and manifest rows.

        This method never deletes objects, inserts manifests, or changes the
        active-version pointer. It reports discrepancies for reviewed repair.
        """
        normalized_market = str(market or "").strip().lower()
        normalized_ticker = str(ticker or "").strip().upper()
        rows = self.manifests.list_versions(normalized_market, normalized_ticker)
        referenced = {str(row["object_key"]) for row in rows}
        schema_versions = {str(row["schema_version"]) for row in rows}
        if not schema_versions:
            schema_versions = {"1"}
        listed = set()
        for schema_version in schema_versions:
            if not schema_version.isdigit() or int(schema_version) < 1:
                raise ValueError("Schema version manifest TSFA tidak valid.")
            prefix = (
                f"tsfa/v{schema_version}/owners/{self._owner_fingerprint}"
                f"/datasets/{normalized_market}/{normalized_ticker}/"
            )
            listed.update(self.objects.list_keys(prefix))
        missing_objects = sorted(referenced - listed)
        orphan_objects = sorted(listed - referenced)
        active_rows = [row for row in rows if row.get("is_active")]
        active_missing = sorted(
            str(row["object_key"]) for row in active_rows
            if str(row["object_key"]) in missing_objects
        )
        return {
            "status": "RECONCILED" if not missing_objects and not orphan_objects else "DISCREPANCIES_FOUND",
            "market": normalized_market,
            "ticker": normalized_ticker,
            "manifest_count": len(rows),
            "object_count": len(listed),
            "missing_object_keys": missing_objects,
            "orphan_object_keys": orphan_objects,
            "active_pointer_missing_object_keys": active_missing,
            "active_pointer_without_manifest": bool(rows) and not active_rows,
            "mutations_performed": False,
        }

    def rollback(self, market: str, ticker: str, version_id: str) -> tuple[dict, bytes]:
        # Verify the target object before moving the active pointer. A missing
        # or corrupt object must never make the currently active dataset unusable.
        candidates = self.manifests.list_versions(market, ticker)
        target = next(
            (row for row in candidates if row.get("version_id") == version_id),
            None,
        )
        if not target:
            raise FileNotFoundError("Versi TSFA tidak ditemukan untuk tenant ini.")
        content = self._load_row(target)
        self.manifests.activate_version(market, ticker, version_id)
        active = self.manifests.get_active(market, ticker)
        if not active or active.get("version_id") != version_id:
            raise RuntimeError("Pointer versi aktif TSFA tidak berhasil diverifikasi setelah rollback.")
        return active, content
