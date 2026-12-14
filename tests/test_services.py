"""hk_services normalisers: official rosters → map records, with the agreed scope filters."""

import unittest

from pipeline.sources import hk_services


class HospitalTest(unittest.TestCase):
    def test_ha_hospital_kept(self):
        rec = hk_services.ha_record({
            "institution_tc": "瑪麗醫院", "institution_eng": "Queen Mary Hospital",
            "address_tc": "香港薄扶林道102號", "address_eng": "102 Pok Fu Lam Road",
            "latitude": 22.2704, "longitude": 114.1316, "with_AE_service_tc": "是",
            "cluster_tc": "香港島醫院聯網", "cluster_eng": "Hong Kong Island Cluster",
        })
        self.assertEqual(rec["kind"], "hospital")
        self.assertEqual(rec["name"], "瑪麗醫院")
        self.assertTrue(rec["ae"])
        self.assertEqual(rec["source"], "ha")

    def test_ha_non_hospital_institution_dropped(self):
        self.assertIsNone(hk_services.ha_record({
            "institution_tc": "麥理浩復康院", "institution_eng": "MacLehose Medical Rehabilitation Centre",
            "latitude": 22.2698, "longitude": 114.1240,
        }))

    def test_private_hospital_kept(self):
        rec = hk_services.private_record({
            "PHF_category_tc": "醫院", "Licence_type_tc": "醫院牌照",
            "PHF_name_tc": "養和醫院", "PHF_name": "Hong Kong Sanatorium & Hospital",
            "PHF_address_tc": "跑馬地山村道2號", "PHF_address": "2 Village Road",
            "Latitude": "22.269588", "Longitude": "114.182953", "Num_HospitalBed": "592",
        })
        self.assertEqual(rec["kind"], "hospital")
        self.assertEqual(rec["beds"], 592)
        self.assertEqual(rec["source"], "dh")

    def test_private_day_procedure_centre_dropped(self):
        self.assertIsNone(hk_services.private_record({
            "PHF_category_tc": "日間醫療中心", "Licence_type_tc": "日間醫療中心牌照",
            "PHF_name_tc": "某中心", "Latitude": "22.3", "Longitude": "114.17",
        }))


class EmergencyServicesTest(unittest.TestCase):
    def feature(self, **attrs):
        a = {"Latitude": 22.3, "Longitude": 114.17}
        a.update(attrs)
        return {"attributes": a, "geometry": {"x": a["Longitude"], "y": a["Latitude"]}}

    def test_fire_station_kept(self):
        rec = hk_services.fire_record(self.feature(Name_TC="中區消防局", Name_ENG="Central Fire Station",
                                                   Address_TC="中環", Address_ENG="Central", FSDID="CEN"))
        self.assertEqual(rec["kind"], "fire_station")
        self.assertEqual(rec["source"], "fsd")

    def test_fireboat_and_sea_rescue_dropped(self):
        for name_tc, name_en in (("中區滅火輪消防局", "Central Fireboat Station"),
                                 ("海上救援西局", "West Sea Rescue Berth"),
                                 ("舊大澳消防局", "Tai O (Old) Fire Station")):
            self.assertIsNone(hk_services.fire_record(self.feature(Name_TC=name_tc, Name_ENG=name_en)))

    def test_police_division_kept(self):
        rec = hk_services.police_record(self.feature(NAME_TC="灣仔分區警署", NAME_EN="Wan Chai Division",
                                                     ADDRESS_TC="灣仔", ADDRESS_EN="Wan Chai", Area_TC="灣仔區"))
        self.assertEqual(rec["kind"], "police_station")
        self.assertEqual(rec["source"], "hkpf")

    def test_police_sub_division_dropped(self):
        self.assertIsNone(hk_services.police_record(self.feature(NAME_TC="山頂分區警署", NAME_EN="Peak Sub-Division")))

    def test_out_of_frame_dropped(self):
        self.assertIsNone(hk_services.fire_record(self.feature(Name_TC="深圳消防局", Name_ENG="Shenzhen Fire Station",
                                                               Latitude=23.0, Longitude=115.0)))


class DedupeTest(unittest.TestCase):
    def test_same_kind_name_nearby_kept_once(self):
        a = {"kind": "hospital", "name": "瑪麗醫院", "name_en": "Queen Mary Hospital", "lat": 22.2704, "lon": 114.1316}
        b = dict(a, name_en="Queen Mary Hospital ")
        self.assertEqual(len(hk_services.dedupe([a, b])), 1)

    def test_different_kinds_same_place_kept(self):
        a = {"kind": "hospital", "name": "北區醫院", "lat": 22.5, "lon": 114.1}
        b = {"kind": "police_station", "name": "北區醫院", "lat": 22.5, "lon": 114.1}
        self.assertEqual(len(hk_services.dedupe([a, b])), 2)


if __name__ == "__main__":
    unittest.main()
