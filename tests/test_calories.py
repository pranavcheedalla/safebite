import sys
import types
import unittest
from unittest.mock import Mock, patch

import requests
import shared

_streamlit_stub = types.ModuleType("streamlit")
_db_stub = types.ModuleType("shared.db")
_ui_stub = types.ModuleType("shared.ui")
with patch.dict(
    sys.modules,
    {
        "streamlit": _streamlit_stub,
        "shared.db": _db_stub,
        "shared.ui": _ui_stub,
    },
):
    from features.calories import search_open_food_facts

for _name, _stub in (("db", _db_stub), ("ui", _ui_stub)):
    if getattr(shared, _name, None) is _stub:
        delattr(shared, _name)


class OpenFoodFactsSearchTests(unittest.TestCase):
    def test_search_maps_food_data_without_an_api_key(self):
        response = Mock()
        response.json.return_value = {
            "products": [
                {
                    "product_name": "Rolled oats",
                    "brands": "Example Brand",
                    "nutriments": {
                        "energy-kcal_100g": 380,
                        "proteins_100g": 13.2,
                    },
                    "ingredients_text": "whole grain oats",
                    "serving_size": "40 g",
                }
            ]
        }

        with patch.object(requests, "get", return_value=response) as get:
            foods = search_open_food_facts("oats")

        self.assertEqual(len(foods), 1)
        self.assertEqual(foods[0]["name"], "Rolled oats (Example Brand)")
        self.assertEqual(foods[0]["calories_100g"], 380)
        self.assertEqual(foods[0]["protein_100g"], 13.2)
        self.assertEqual(foods[0]["ingredients"], "whole grain oats")
        self.assertEqual(foods[0]["units"]["Serving (40g)"], 40)
        params = get.call_args.kwargs["params"]
        self.assertEqual(params["search_terms"], "oats")
        self.assertNotIn("api_key", params)

    def test_search_skips_products_without_calorie_data(self):
        response = Mock()
        response.json.return_value = {
            "products": [
                {
                    "product_name": "Unknown nutrition",
                    "nutriments": {"proteins_100g": 4},
                },
                {
                    "product_name": "Energy in kilojoules",
                    "nutriments": {"energy_100g": 418.4},
                },
            ]
        }

        with patch.object(requests, "get", return_value=response):
            foods = search_open_food_facts("food")

        self.assertEqual(len(foods), 1)
        self.assertEqual(foods[0]["name"], "Energy in kilojoules")
        self.assertEqual(foods[0]["calories_100g"], 100)


if __name__ == "__main__":
    unittest.main()
