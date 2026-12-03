import unittest
from gerar_m3u import merge_incremental, channel_from_object, canonical_url


def ch(cid, name=None):
    return {"id": cid, "name": name or cid, "url": f"https://stream.example/{cid}.m3u8",
            "logo": "", "category": "Filmes", "network_id": ""}


class IncrementalTests(unittest.TestCase):
    def test_keeps_missing_until_sixth_successful_scan(self):
        state = {"channels": {"A": ch("A")}, "misses": {}}
        for expected in range(1, 6):
            state, removed = merge_incremental([], state)
            self.assertIn("A", state["channels"])
            self.assertEqual(state["misses"]["A"], expected)
            self.assertEqual(removed, [])
        state, removed = merge_incremental([], state)
        self.assertNotIn("A", state["channels"])
        self.assertEqual(removed, ["A"])

    def test_returning_channel_resets_counter(self):
        state = {"channels": {"A": ch("A")}, "misses": {"A": 5}}
        state, removed = merge_incremental([ch("A", "Canal A")], state)
        self.assertEqual(state["misses"]["A"], 0)
        self.assertEqual(state["channels"]["A"]["name"], "Canal A")
        self.assertEqual(removed, [])

    def test_new_channel_is_added(self):
        state = {"channels": {}, "misses": {}}
        state, _ = merge_incremental([ch("NOVO")], state)
        self.assertIn("NOVO", state["channels"])

    def test_extracts_original_category_and_name(self):
        obj = {"id": 42, "name": "Canal Teste",
               "video_url": "https://stream.example/live.m3u8?network_id=42",
               "meta": {"categories": [{"name": "Notícias"}]}}
        result = channel_from_object(obj)
        self.assertEqual(result["name"], "Canal Teste")
        self.assertEqual(result["category"], "Notícias")
        self.assertEqual(result["id"], "42")

    def test_rejects_invalid_url(self):
        self.assertEqual(canonical_url(""), "")


if __name__ == "__main__":
    unittest.main()
