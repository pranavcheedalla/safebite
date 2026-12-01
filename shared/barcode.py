"""
Shared barcode tools. Used by the Food Scanner AND the Calorie Tracker.

lookup_barcode("737628064502") -> product info from Open Food Facts
read_barcode_from_image(image) -> the barcode number found in a photo
"""
import requests

API_URL = "https://world.openfoodfacts.org/api/v2/product/{}.json"


def lookup_barcode_status(code):
    """Return (product, status), where status is ok, not_found, invalid or network."""
    code = code.strip()
    if code == "":
        return None, "invalid"

    try:
        response = requests.get(
            API_URL.format(code),
            headers={"User-Agent": "SafeBite-StudentProject/1.0"},
            timeout=10,
        )
        data = response.json()
    except Exception:
        return None, "network"

    if data.get("status") != 1:
        return None, "not_found"

    product = data["product"]
    nutrients = product.get("nutriments", {})

    # Allergen and trace tags look like "en:peanuts", so remove the "en:" prefix.
    allergens = []
    tags = product.get("allergens_tags", [])
    for i in range(len(tags)):
        tag = tags[i]
        if ":" in tag:
            tag = tag.split(":")[1]
        allergens.append(tag.replace("-", " "))

    traces = []
    for tag in product.get("traces_tags", []):
        if ":" in tag:
            tag = tag.split(":")[1]
        trace = tag.replace("-", " ").strip()
        if trace:
            traces.append(trace)

    return {
        "name": product.get("product_name") or "Unknown product",
        "ingredients": (product.get("ingredients_text") or "").lower(),
        "allergens": allergens,
        "traces": traces,
        "calories_per_100g": nutrients.get("energy-kcal_100g"),
        "calories_per_serving": nutrients.get("energy-kcal_serving"),
        "serving_size": product.get("serving_size"),
        "image_url": product.get("image_url"),
    }, "ok"


def lookup_barcode(code):
    """
    Looks up a barcode. Returns a dict like:
    {
        "name": "Peanut Butter",
        "ingredients": "roasted peanuts, sugar, salt",
        "allergens": ["peanuts"],
        "calories_per_100g": 588,
        "calories_per_serving": 190,   (can be None)
        "serving_size": "32 g",        (can be None)
    }
    Returns None if the product isn't found or the request fails.
    """
    product, _ = lookup_barcode_status(code)
    return product


def read_barcode_from_image(image):
    """
    Takes a photo (from st.camera_input or st.file_uploader) and returns the
    barcode number as a string, or None if no barcode was found.
    Needs pyzbar + the zbar system library (see README).
    """
    try:
        from PIL import Image
        from pyzbar.pyzbar import decode
    except Exception:
        return None

    picture = Image.open(image)
    results = decode(picture)
    if len(results) == 0:
        return None
    return results[0].data.decode("utf-8")
