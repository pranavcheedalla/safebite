import json
import sys
import types
import unittest
from unittest.mock import Mock, patch

import shared

_db_stub = types.ModuleType("shared.db")
with patch.dict(sys.modules, {"shared.db": _db_stub}):
    from features import calories

if getattr(shared, "db", None) is _db_stub:
    delattr(shared, "db")


class GeminiFoodLookupTests(unittest.TestCase):
    def setUp(self):
        calories.lookup_food_with_gemini.clear()
        self.lookup = calories.lookup_food_with_gemini.__wrapped__

    def test_lookup_returns_structured_nutrition_estimate(self):
        result = {
            "name": "Cooked white rice (1 cup)",
            "calories": 205,
            "protein": 4.3,
            "notes": "Based on 1 cup cooked rice.",
        }
        client = Mock()
        client.models.generate_content.return_value.text = json.dumps(result)

        with patch.object(calories.genai, "Client", return_value=client) as create_client:
            nutrition = self.lookup("1 cup rice", "test-key")

        self.assertEqual(nutrition, result)
        create_client.assert_called_once_with(api_key="test-key")
        client.models.generate_content.assert_called_once()

    def test_busy_model_falls_back_to_the_next_one(self):
        result = {"name": "Rice (1 cup)", "calories": 205, "protein": 4.3, "notes": "", "ingredients": "rice"}
        busy = calories.APIError(503, {"error": {"code": 503, "message": "high demand", "status": "UNAVAILABLE"}})
        ok = Mock(text=json.dumps(result))
        client = Mock()
        client.models.generate_content.side_effect = [busy, ok]

        with patch.object(calories.genai, "Client", return_value=client):
            nutrition = self.lookup("1 cup rice", "test-key")

        self.assertEqual(nutrition, result)
        models_tried = [c.kwargs["model"] for c in client.models.generate_content.call_args_list]
        self.assertEqual(models_tried, calories.GEMINI_MODELS[:2])

    def test_lookup_reports_invalid_json(self):
        client = Mock()
        client.models.generate_content.return_value.text = "not valid JSON"

        with patch.object(calories.genai, "Client", return_value=client), patch.object(
            calories.st, "error"
        ) as show_error:
            nutrition = self.lookup("rice", "test-key")

        self.assertIsNone(nutrition)
        show_error.assert_called_once()


class CalorieAllergyCheckTests(unittest.TestCase):
    user = {"allergies": ["milk", "egg"], "allergy_details": {"milk": {"severity": "Severe"}}}

    def test_allergen_in_typical_ingredients_is_flagged_with_severity(self):
        food = {"name": "Nutella (2 tbsp)", "ingredients": "sugar, palm oil, hazelnuts, skim milk powder, cocoa"}
        self.assertEqual(calories.allergy_hits(food, self.user, "nutella"), [("milk", "milk", "Severe")])

    def test_related_ingredient_names_are_flagged(self):
        food = {"name": "Protein shake (1 bottle)", "ingredients": "water, whey protein, cocoa"}
        self.assertEqual([a for a, _, _ in calories.allergy_hits(food, self.user)], ["milk"])

    def test_typed_text_is_checked_even_without_ingredients(self):
        food = {"name": "Scrambled (2 large)", "ingredients": ""}
        self.assertEqual([a for a, _, _ in calories.allergy_hits(food, self.user, "2 scrambled eggs")], ["egg"])

    def test_eggplant_is_not_egg_and_safe_food_is_clear(self):
        food = {"name": "Grilled eggplant (1 cup)", "ingredients": "eggplant, olive oil, salt"}
        self.assertEqual(calories.allergy_hits(food, self.user, "grilled eggplant"), [])


if __name__ == "__main__":
    unittest.main()
