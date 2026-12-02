import unittest

from app import app
from positive_records import get_positive_record


class PositiveRewardLookupTests(unittest.TestCase):
    def test_ka_09_1234_qualifies_for_automatic_25_point_reward(self):
        record = get_positive_record("KA-09-1234")

        self.assertTrue(record["eligible"])
        self.assertEqual(record["monitoring_points"], 5)
        self.assertEqual(record["reward_points"], 25)
        self.assertIn("proper lane discipline", record["reward_reason"])

    def test_evidence_archive_and_toll_lookup_show_reward_and_reason(self):
        client = app.test_client()

        archive = client.get("/evidence?registration=KA-09-1234")
        toll = client.get("/toll-point?registration=KA-09-1234")

        for response in (archive, toll):
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"25 REWARD POINTS", response.data)
            self.assertIn(b"Followed all the rules", response.data)
            self.assertIn(b"lane discipline", response.data)


if __name__ == "__main__":
    unittest.main()
