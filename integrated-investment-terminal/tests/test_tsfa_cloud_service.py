import unittest
from datetime import datetime, timezone

from tsfa_cloud_service import TSFACloudDatasetService
from tsfa_object_storage import build_tsfa_manifest

PRINCIPAL = "https://accounts.example.com|cloud-service-test"


class FakeStore:
    def __init__(self): self.objects={}
    def put_immutable(self,key,content,*,content_type,sha256):
        self.objects[key]=content
    def get(self,key): return self.objects[key]
    def exists(self,key): return key in self.objects
    def list_keys(self,prefix): return sorted(key for key in self.objects if key.startswith(prefix))


class FakeManifests:
    def __init__(self): self.rows={}; self.active={}
    def publish(self,manifest,key,version_id,metadata):
        row={"version_id":version_id,"object_key":key,"content_sha256":manifest.content_sha256,
             "byte_length":manifest.byte_length,"content_type":manifest.content_type,
             "schema_version":int(manifest.schema_version),"created_at":manifest.created_at,
             "metadata":metadata}
        self.rows[(manifest.market,manifest.ticker,version_id)]=row
        self.active[(manifest.market,manifest.ticker)]=version_id
    def get_active(self,market,ticker):
        version=self.active.get((market,ticker))
        return self.rows.get((market,ticker,version)) if version else None
    def list_versions(self,market,ticker):
        active = self.active.get((market, ticker))
        return [
            {**row, "is_active": row["version_id"] == active}
            for (m,t,_),row in self.rows.items() if (m,t)==(market,ticker)
        ]
    def activate_version(self,market,ticker,version_id):
        if (market,ticker,version_id) not in self.rows: raise FileNotFoundError()
        self.active[(market,ticker)]=version_id

    def set_active_missing(self, market, ticker):
        self.active.pop((market, ticker), None)


class TSFACloudServiceTests(unittest.TestCase):
    def test_save_active_load_and_rollback(self):
        store, manifests = FakeStore(), FakeManifests()
        service=TSFACloudDatasetService(PRINCIPAL,store=store,manifests=manifests)
        csv1=b"Date,Close,Volume\n2026-01-01,100,1000\n2026-01-02,101,1100\n"
        first=service.save_csv(market="indonesia",ticker="BBCA",content=csv1,filename="bbca.csv")
        self.assertEqual(first["status"],"SAVED")
        active=service.load_active("indonesia","BBCA")
        self.assertEqual(active[1],csv1)
        csv2=b"Date,Close,Volume\n2026-01-01,100,1000\n2026-01-02,103,1200\n"
        second=service.save_csv(market="indonesia",ticker="BBCA",content=csv2,filename="bbca-v2.csv")
        self.assertNotEqual(first["version_id"],second["version_id"])
        self.assertEqual(service.load_active("indonesia","BBCA")[1],csv2)
        rolled, content=service.rollback("indonesia","BBCA",first["version_id"])
        self.assertEqual(rolled["version_id"],first["version_id"])
        self.assertEqual(content,csv1)

    def test_rollback_does_not_move_pointer_when_target_object_is_missing(self):
        store, manifests = FakeStore(), FakeManifests()
        service=TSFACloudDatasetService(PRINCIPAL,store=store,manifests=manifests)
        csv1=b"Date,Close,Volume\n2026-01-01,100,1000\n2026-01-02,101,1100\n"
        first=service.save_csv(market="indonesia",ticker="BBCA",content=csv1,filename="one.csv")
        csv2=b"Date,Close,Volume\n2026-01-01,100,1000\n2026-01-02,102,1100\n"
        second=service.save_csv(market="indonesia",ticker="BBCA",content=csv2,filename="two.csv")
        key=manifests.rows[("indonesia","BBCA",first["version_id"])]["object_key"]
        del store.objects[key]
        with self.assertRaises(KeyError):
            service.rollback("indonesia","BBCA",first["version_id"])
        self.assertEqual(manifests.active[("indonesia","BBCA")],second["version_id"])

    def test_reconcile_reports_orphan_objects_and_missing_manifest_objects_without_mutation(self):
        store, manifests = FakeStore(), FakeManifests()
        service = TSFACloudDatasetService(PRINCIPAL, store=store, manifests=manifests)
        csv1 = b"Date,Close,Volume\\n2026-01-01,100,1000\\n2026-01-02,101,1100\\n"
        first = service.save_csv(market="indonesia", ticker="BBCA", content=csv1, filename="one.csv")
        csv2 = b"Date,Close,Volume\\n2026-01-01,100,1000\\n2026-01-02,102,1100\\n"
        second = service.save_csv(market="indonesia", ticker="BBCA", content=csv2, filename="two.csv")
        second_key = manifests.rows[("indonesia", "BBCA", second["version_id"])]["object_key"]
        del store.objects[second_key]
        orphan_key = "tsfa/v1/owners/" + service._owner_fingerprint + "/datasets/indonesia/BBCA/" + "f" * 64 + ".csv"
        store.objects[orphan_key] = b"orphan"
        before_active = dict(manifests.active)
        report = service.reconcile("indonesia", "BBCA")
        self.assertEqual(report["status"], "DISCREPANCIES_FOUND")
        self.assertEqual(report["missing_object_keys"], [second_key])
        self.assertEqual(report["orphan_object_keys"], [orphan_key])
        self.assertEqual(report["active_pointer_missing_object_keys"], [second_key])
        self.assertFalse(report["mutations_performed"])
        self.assertEqual(manifests.active, before_active)
        self.assertIn(first["version_id"], [row["version_id"] for row in manifests.list_versions("indonesia", "BBCA")])

    def test_reconcile_reports_active_pointer_without_manifest(self):
        store, manifests = FakeStore(), FakeManifests()
        service = TSFACloudDatasetService(PRINCIPAL, store=store, manifests=manifests)
        csv1 = b"Date,Close,Volume\\n2026-01-01,100,1000\\n2026-01-02,101,1100\\n"
        service.save_csv(market="indonesia", ticker="BBCA", content=csv1, filename="one.csv")
        manifests.set_active_missing("indonesia", "BBCA")
        report = service.reconcile("indonesia", "BBCA")
        self.assertTrue(report["active_pointer_without_manifest"])

    def test_invalid_csv_is_rejected_before_object_write(self):
        store, manifests = FakeStore(), FakeManifests()
        service=TSFACloudDatasetService(PRINCIPAL,store=store,manifests=manifests)
        with self.assertRaises(ValueError):
            service.save_csv(market="indonesia",ticker="BBCA",content=b"not,csv\na,b\n",filename="bad.csv")
        self.assertEqual(store.objects,{})
        self.assertEqual(manifests.rows,{})


if __name__ == "__main__": unittest.main()
