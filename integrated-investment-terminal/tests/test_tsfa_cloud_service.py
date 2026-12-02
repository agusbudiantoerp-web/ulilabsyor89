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
        return [v for (m,t,_),v in self.rows.items() if (m,t)==(market,ticker)]
    def activate_version(self,market,ticker,version_id):
        if (market,ticker,version_id) not in self.rows: raise FileNotFoundError()
        self.active[(market,ticker)]=version_id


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
        csv1=b"Date,Close,Volume\\n2026-01-01,100,1000\\n2026-01-02,101,1100\\n"
        first=service.save_csv(market="indonesia",ticker="BBCA",content=csv1,filename="one.csv")
        csv2=b"Date,Close,Volume\\n2026-01-01,100,1000\\n2026-01-02,102,1100\\n"
        second=service.save_csv(market="indonesia",ticker="BBCA",content=csv2,filename="two.csv")
        key=manifests.rows[("indonesia","BBCA",first["version_id"])]["object_key"]
        del store.objects[key]
        with self.assertRaises(KeyError):
            service.rollback("indonesia","BBCA",first["version_id"])
        self.assertEqual(manifests.active[("indonesia","BBCA")],second["version_id"])

    def test_invalid_csv_is_rejected_before_object_write(self):
        store, manifests = FakeStore(), FakeManifests()
        service=TSFACloudDatasetService(PRINCIPAL,store=store,manifests=manifests)
        with self.assertRaises(ValueError):
            service.save_csv(market="indonesia",ticker="BBCA",content=b"not,csv\na,b\n",filename="bad.csv")
        self.assertEqual(store.objects,{})
        self.assertEqual(manifests.rows,{})


if __name__ == "__main__": unittest.main()
