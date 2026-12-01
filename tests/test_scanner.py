import sys
import types
import unittest


streamlit = types.ModuleType("streamlit")
sys.modules.setdefault("streamlit", streamlit)

from features.scanner import check_food, checksum_ok, find_product, normalize_barcode, validate_barcode


class ScannerMatchingTests(unittest.TestCase):
    def test_milk_alias_match_is_an_avoid(self):
        level, reasons = check_food(
            {"ingredients": "oats, whey, honey", "allergens": ["milk"], "traces": []},
            {"allergies": ["milk"], "medications": [], "avoid_foods": []},
        )
        self.assertEqual(level, "avoid")
        self.assertTrue(reasons)

    def test_all_matching_saved_allergies_are_reported_from_ingredients(self):
        allergies = ["milk", "peanut", "pork", "egg"]
        level, reasons = check_food(
            {
                "ingredients": "milk powder, peanuts, pork, eggs",
                "allergens": [],
                "traces": [],
            },
            {"allergies": allergies, "medications": [], "avoid_foods": []},
        )

        self.assertEqual(level, "avoid")
        for allergy in allergies:
            self.assertTrue(
                any(f"Contains {allergy}" in reason for reason in reasons),
                f"Expected an ingredient match for {allergy!r}.",
            )

    def test_eggplant_does_not_match_egg(self):
        level, reasons = check_food(
            {"ingredients": "eggplant, salt", "allergens": [], "traces": []},
            {"allergies": ["egg"], "medications": [], "avoid_foods": []},
        )
        self.assertEqual(level, "safe")
        self.assertEqual(reasons, [])

    def test_severe_cross_contact_is_avoid(self):
        level, reasons = check_food(
            {"ingredients": "oats, sugar", "allergens": [], "traces": ["milk"]},
            {
                "allergies": ["milk"],
                "medications": [],
                "avoid_foods": [],
                "allergy_details": {"milk": {"severity": "Severe"}},
            },
        )
        self.assertEqual(level, "avoid")
        self.assertTrue(any("May contain milk" in reason for reason in reasons))
        self.assertTrue(any("allergy is marked severe" in reason for reason in reasons))

    def test_missing_data_is_caution(self):
        level, reasons = check_food(
            {"ingredients": "", "allergens": [], "traces": []},
            {"allergies": ["milk"], "medications": [], "avoid_foods": []},
        )
        self.assertEqual(level, "caution")
        self.assertTrue(any("no ingredient or allergen" in reason for reason in reasons))

    def test_allergy_match_in_product_name_is_avoid_when_ingredients_are_missing(self):
        level, reasons = check_food(
            {
                "name": "Pork sausage links",
                "ingredients": "",
                "allergens": [],
                "traces": [],
            },
            {"allergies": ["pork"], "medications": [], "avoid_foods": []},
        )
        self.assertEqual(level, "avoid")
        self.assertTrue(any("Product name suggests pork" in reason for reason in reasons))

    def test_no_personal_restrictions_is_caution(self):
        level, reasons = check_food(
            {"ingredients": "oats, sugar", "allergens": [], "traces": []},
            {"allergies": [], "medications": [], "avoid_foods": []},
        )
        self.assertEqual(level, "caution")
        self.assertIn(
            "No personal restrictions are saved. "
            "A personalized assessment cannot be completed.",
            reasons,
        )

    def test_allergy_overrides_caution(self):
        level, _ = check_food(
            {"ingredients": "milk, sugar", "allergens": ["milk"], "traces": []},
            {"allergies": ["milk"], "medications": ["Warfarin"], "avoid_foods": ["sugar"]},
        )
        self.assertEqual(level, "avoid")


class BarcodeTests(unittest.TestCase):
    def test_example_barcodes_pass_checksum(self):
        self.assertTrue(checksum_ok("3017620422003"))
        self.assertTrue(checksum_ok("737628064502"))

    def test_mistyped_barcode_fails_checksum(self):
        self.assertFalse(checksum_ok("3017620422004"))
        self.assertIsNotNone(validate_barcode("3017620422004"))

    def test_normalize_keeps_leading_zeroes_and_removes_separators(self):
        self.assertEqual(normalize_barcode(" 01234-567890 "), "01234567890")

    def test_invalid_lengths_are_rejected(self):
        self.assertIn("8, 12, 13 or 14", validate_barcode("1234"))


if __name__ == "__main__":
    unittest.main()
