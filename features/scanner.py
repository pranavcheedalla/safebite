"""
FOOD SCANNER  (owner: Pranav)

Scans are saved to user["scan_history"] as
{"code", "name", "level", "reasons", "time"}
level is always "safe", "caution" or "avoid" (the Profile tab reads it).
"""
import html
import io
import os
import re
from datetime import datetime

import streamlit as st
from shared import db
from shared.barcode import lookup_barcode_status, read_barcode_from_image
from shared.interactions import FOOD_DRUG_INTERACTIONS

# ------------------------------------------------------------------ settings
DATA_SOURCE = "Open Food Facts"       # change this if barcode.py uses another source
EXAMPLES = [("Nutella", "3017620422003"), ("Thai peanut noodles", "737628064502")]
# The developer playground is hidden unless you start the app with SAFEBITE_DEV=1
DEV_TOOLS_ENABLED = os.environ.get("SAFEBITE_DEV") == "1"

TYPE, CAMERA, UPLOAD = "Type barcode", "Use camera", "Upload photo"

# ------------------------------------------------------------- matching data
_MILK = ["milk", "dairy", "whey", "casein", "caseinate", "lactose", "buttermilk",
         "cheese", "yogurt", "yoghurt", "ghee", "lactoglobulin"]
_WHEAT = ["wheat", "gluten", "semolina", "spelt", "durum", "farina", "bulgur",
          "couscous", "seitan"]
_TREE_NUTS = ["nut", "almond", "hazelnut", "walnut", "cashew", "pecan",
              "pistachio", "macadamia", "brazil nut"]
_SOY = ["soy", "soya", "soybean", "soja", "edamame", "tofu", "miso", "tempeh"]
RELATED_TERMS = {
    "milk": _MILK, "dairy": _MILK, "lactose": _MILK,
    "egg": ["egg", "albumin", "albumen", "ovalbumin", "lysozyme", "mayonnaise", "meringue"],
    "peanut": ["peanut", "groundnut", "arachis"],
    "nut": _TREE_NUTS + ["peanut", "groundnut"],
    "tree nut": _TREE_NUTS,
    "soy": _SOY, "soybean": _SOY,
    "wheat": _WHEAT, "gluten": _WHEAT + ["barley", "rye"],
    "shellfish": ["shrimp", "prawn", "crab", "lobster", "crayfish", "crustacean",
                  "mollusc", "mollusk", "clam", "oyster", "mussel", "scallop", "squid"],
    "fish": ["fish", "anchovy", "anchovies", "cod", "salmon", "tuna", "tilapia",
             "haddock", "sardine"],
    "sesame": ["sesame", "tahini"],
    "sulfite": ["sulfite", "sulphite", "sulphur dioxide", "sulfur dioxide"],
}
LEVEL_RANK = {"safe": 0, "caution": 1, "avoid": 2}


def _singular(word):
    word = word.strip().lower()
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    return word


def term_variants(term):
    base = _singular(term)
    variants = [base, term.strip().lower()] + RELATED_TERMS.get(base, [])
    return list(dict.fromkeys(v for v in variants if v))


def contains_term(term, text):
    """Whole-word match: 'egg' matches 'eggs' but not 'eggplant'."""
    pattern = r"(?<![a-z0-9])" + re.escape(term.lower()) + r"(?:e?s)?(?![a-z0-9])"
    return re.search(pattern, text) is not None


def find_match(term, text):
    for variant in term_variants(term):
        if contains_term(variant, text):
            return variant
    return None


def check_food(product, user):
    """Returns (level, reasons). level is "safe", "caution" or "avoid"."""
    level = "safe"
    reasons = []

    def raise_level(new):
        nonlocal level
        if LEVEL_RANK[new] > LEVEL_RANK[level]:      # never downgrade
            level = new

    def add(reason):
        if reason not in reasons:
            reasons.append(reason)

    if not any([
        user.get("allergies"),
        user.get("medications"),
        user.get("avoid_foods"),
    ]):
        raise_level("caution")
        add(
            "No personal restrictions are saved. "
            "A personalized assessment cannot be completed."
        )

    ingredients = (product.get("ingredients") or "").lower()
    allergens = [str(a).lower() for a in (product.get("allergens") or [])]
    traces = [str(a).lower() for a in (product.get("traces") or [])]
    searchable = ingredients + ", " + ", ".join(allergens)
    name_searchable = (product.get("name") or "").lower()
    trace_text = ", ".join(traces)

    if not ingredients.strip() and not allergens and not traces:
        raise_level("caution")
        add("This product has no ingredient or allergen information, so it can't be checked.")

    for allergy in user.get("allergies", []):
        hit = find_match(allergy, searchable)
        if hit:
            raise_level("avoid")
            if hit in (allergy.strip().lower(), _singular(allergy)):
                add(f"Contains {allergy}, which is on your allergy list.")
            else:
                add(f"Contains {hit}, a source of {allergy} (on your allergy list).")
        else:
            name_hit = find_match(allergy, name_searchable)
            if name_hit:
                raise_level("avoid")
                add(
                    f"Product name suggests {name_hit}, which matches your allergy list. "
                    "Verify the physical product label."
                )
            else:
                trace_hit = find_match(allergy, trace_text)
                if trace_hit:
                    details = user.get("allergy_details", {}).get(allergy.strip().lower(), {})
                    severity = str(
                        details.get("severity", "")
                    ).strip().lower()

                    if severity == "severe":
                        raise_level("avoid")
                    else:
                        raise_level("caution")

                    severity_note = (
                        f" Your allergy is marked {severity}."
                        if severity else ""
                    )

                    add(
                        f"May contain {trace_hit}, "
                        f"a possible source of {allergy}."
                        f"{severity_note}"
                    )

    for medication in user.get("medications", []):
        for drug, pairs in FOOD_DRUG_INTERACTIONS.items():
            if contains_term(drug, medication.lower()):
                for food, message in pairs:
                    if find_match(food, searchable):
                        raise_level("caution")
                        add(f"{medication}: {message}")

    for food in user.get("avoid_foods", []):
        if find_match(food, searchable):
            raise_level("caution")
            add(f"Contains {food}, which is on your foods-to-avoid list.")

    return level, reasons


# ---------------------------------------------------------- barcode handling
def normalize_barcode(value):
    """Remove spaces and hyphens, keep leading zeroes."""
    return re.sub(r"[\s-]+", "", str(value or ""))


def checksum_ok(code):
    """Standard GTIN check digit (8, 12, 13 and 14 digits)."""
    digits = [int(c) for c in code]
    body, check = digits[:-1], digits[-1]
    total = sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    return (10 - total % 10) % 10 == check


def validate_barcode(code, skip_checksum=False):
    """Returns an error message, or None if the barcode looks valid."""
    if not code:
        return "Enter the barcode digits printed on the package."
    if not code.isascii() or not code.isdigit():
        return "Use digits only. Spaces and hyphens are removed automatically."
    if len(code) not in (8, 12, 13, 14):
        return f"This barcode has {len(code)} digits. Product barcodes have 8, 12, 13 or 14."
    if not skip_checksum and not checksum_ok(code):
        return ("These digits don't pass the barcode check, so one is probably mistyped. "
                "Re-check the number, or tick 'Skip typo check' for store-made codes.")
    return None


def find_product(code):
    """Looks the code up, also trying the UPC-A / EAN-13 leading-zero variant.
    Returns (product, status). status is ok, not_found or network."""
    candidates = [code]
    if len(code) == 12:
        candidates.append("0" + code)
    elif len(code) == 13 and code.startswith("0"):
        candidates.append(code[1:])
    last_status = "not_found"
    for candidate in candidates:
        product, status = lookup_barcode_status(candidate)
        if product:
            return product, "ok"
        if status == "network":
            last_status = "network"
    return None, last_status


def read_code_from_photo(photo):
    """Tries the photo as-is, then enhanced, enlarged and rotated copies."""
    try:
        photo.seek(0)
        raw = photo.read()
    except Exception:
        return ""
    attempts = [raw]
    try:
        from PIL import Image, ImageOps
        base = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("L")
        base = ImageOps.autocontrast(base)
        variants = [base]
        if base.width < 1000:
            variants.append(base.resize((base.width * 2, base.height * 2)))
        variants += [base.rotate(angle, expand=True) for angle in (90, 180, 270)]
        for image in variants:
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
            attempts.append(buffer.getvalue())
    except Exception:
        pass
    for data in attempts:
        try:
            code = normalize_barcode(read_barcode_from_image(io.BytesIO(data)))
        except Exception:
            continue
        if code:
            return code
    return ""


# ------------------------------------------------------------------- styling
# Red, yellow and green are used ONLY for verdicts.
CSS = """
<style>
.sb-label{font-size:.75rem;letter-spacing:.1em;text-transform:uppercase;
 color:#66706A;margin:16px 0 6px;font-weight:600}
.sbv{background:#FFFCF5;border:1.5px solid #1D2622;border-radius:10px;
 box-shadow:6px 6px 0 var(--c);padding:18px 22px;margin:10px 6px 20px 0;
 display:flex;gap:18px;align-items:flex-start}
.stApp .sbv-stamp{color:#fff;font-size:.72rem;font-weight:700;letter-spacing:.12em;
 text-transform:uppercase;padding:5px 10px;border:1.5px solid #1D2622;
 border-radius:4px;transform:rotate(-3deg);flex:none;margin-top:4px}
.sbv-title{font-family:'Fraunces',Georgia,serif;font-size:1.7rem;font-weight:700;
 line-height:1.1}
.sbv-sub{color:#66706A;margin-top:4px}
.sbv ul{margin:12px 0 0 18px;padding:0}
.sbv li{margin:3px 0}
.sb-chip{display:inline-block;padding:3px 11px;margin:3px 6px 3px 0;border-radius:4px;
 font-size:.85rem;background:#EFE8D6;border:1px solid #1D2622}
.sb-chip-bad{background:#F6D5CC;color:#A63A25;font-weight:700}
.sb-chip-caution{background:#F8E5B5;color:#7A5510;font-weight:700}
.sb-empty{border:1.5px dashed #1D2622;border-radius:10px;padding:22px;
 background:rgba(255,252,245,.6)}
.sb-empty b{font-family:'Fraunces',Georgia,serif;font-size:1.15rem}
.sb-fine{color:#66706A;font-size:.8rem}
.sbc{background:#FFFCF5;border:1.5px solid #1D2622;border-radius:10px;
 box-shadow:4px 4px 0 #DDD4C0;padding:16px 18px}
.sbc-h{font-family:'Fraunces',Georgia,serif;font-weight:700;font-size:1.15rem;margin-bottom:4px}
.sbc-g{margin:12px 0 4px;font-size:.72rem;text-transform:uppercase;
 letter-spacing:.1em;color:#66706A;font-weight:600}
.sbc-none{color:#66706A;font-size:.88rem}
.sbc-last{border-top:1px dashed #1D2622;margin-top:14px;padding-top:10px;font-size:.9rem}
.sbc-dot{display:inline-block;width:10px;height:10px;border-radius:50%;
 margin-right:8px;border:1px solid #1D2622}
@media (max-width: 640px){
 .sbv{padding:14px;gap:10px}
 .sbv-stamp{font-size:.62rem;padding:4px 7px}
 .sbv-title{font-size:1.35rem}
 .sbc{margin-top:8px}
}
</style>
"""

VERDICTS = {
    "avoid": ("#C0392B", "Avoid", "Do not eat this",
              "Something in it matches your profile."),
    "caution": ("#D18A12", "Caution", "Check before eating",
                "Something here needs a second look."),
    "safe": ("#2E7D4F", "Clear", "No conflicts found",
             "Nothing in the available product data matches your profile."),
}


def esc(value):
    """Product data comes from the internet, so escape it before using it in HTML."""
    return html.escape(str(value))


def show_result(level, reasons):
    color, label, title, subtitle = VERDICTS[level]
    items = "".join(f"<li>{esc(r)}</li>" for r in reasons)
    block = f"<ul>{items}</ul>" if reasons else ""
    st.markdown(
        f"<div class='sbv' style='--c:{color}'>"
        f"<div class='sbv-stamp' style='background:{color}'>{label}</div>"
        f"<div><div class='sbv-title'>{title}</div>"
        f"<div class='sbv-sub'>{subtitle}</div>{block}</div></div>",
        unsafe_allow_html=True,
    )


def allergen_chips(allergens, user):
    """Allergen tags; ones that match your allergies turn red."""
    if not allergens:
        return "<span class='sb-chip'>None listed</span>"
    chips = []
    for allergen in allergens:
        bad = any(find_match(a, str(allergen).lower()) for a in user.get("allergies", []))
        css = "sb-chip sb-chip-bad" if bad else "sb-chip"
        chips.append(f"<span class='{css}'>{esc(allergen)}</span>")
    return "".join(chips)


def trace_chips(traces, user):
    """Show possible cross-contact separately from confirmed allergen tags."""
    if not traces:
        return ""
    matching = [
        trace for trace in traces
        if any(find_match(a, str(trace).lower()) for a in user.get("allergies", []))
    ]
    if not matching:
        return ""
    chips = "".join(
        f"<span class='sb-chip sb-chip-caution'>May contain {esc(trace)}</span>"
        for trace in matching
    )
    return (
        "<div class='sb-label' style='margin-top:12px'>Possible cross-contact</div>"
        + chips
    )


def number_text(value, unit):
    return f"{round(value)} {unit}" if isinstance(value, (int, float)) else "n/a"


# -------------------------------------------------------------- page pieces
def load_example(username, code):
    """Button callback: fill the barcode box and run the lookup on the next rerun."""
    st.session_state[f"scanner_mode_{username}"] = TYPE
    st.session_state[f"barcode_input_{username}"] = code
    st.session_state[f"scanner_autorun_{username}"] = code


def show_checks_panel(user):
    """Right-hand card: what each scan is checked against, plus the last saved scan."""
    groups = [("allergies", "Allergies"), ("medications", "Medications"),
              ("avoid_foods", "Foods to avoid")]
    if any(user.get(field) for field, _ in groups):
        body = ""
        for field, label in groups:
            items = user.get(field, [])
            chips = "".join(f"<span class='sb-chip'>{esc(i)}</span>" for i in items)
            body += f"<div class='sbc-g'>{label}</div>" + (chips or "<span class='sbc-none'>None added</span>")
    else:
        body = ("<div class='sbc-none' style='margin-top:8px'>Nothing added yet. Add allergies, "
                "medications or foods to avoid in the Profile tab, and every scan will be "
                "checked against them.</div>")

    history = [h for h in user.get("scan_history", []) if h.get("code")]
    if history:
        last = history[-1]
        color = VERDICTS.get(last.get("level"), VERDICTS["safe"])[0]
        label = {"safe": "Clear", "caution": "Caution", "avoid": "Avoid"}.get(last.get("level"), "Unknown")
        footer = (f"<div class='sbc-last'><span class='sbc-dot' style='background:{color}'></span>"
                  f"<b>{esc(last.get('name', 'Unknown'))}</b> - {label}"
                  f"<div class='sbc-none'>Last saved scan, {esc(last.get('time', ''))}</div></div>")
    else:
        footer = "<div class='sbc-last sbc-none'>No saved scans yet.</div>"

    st.markdown(f"<div class='sbc'><div class='sbc-h'>Checking against</div>{body}{footer}</div>",
                unsafe_allow_html=True)


def show_barcode_form(username):
    mode = st.radio("How do you want to enter the barcode?", [TYPE, CAMERA, UPLOAD],
                    horizontal=True, key=f"scanner_mode_{username}")
    code, photo, skip = "", None, False
    with st.form(f"scanner_lookup_{username}_{mode}", border=False):
        if mode == TYPE:
            code = st.text_input("Barcode number", key=f"barcode_input_{username}",
                                 placeholder="e.g. 3017620422003",
                                 help="Spaces and hyphens are removed. Leading zeroes are kept.")
            skip = st.checkbox("Skip typo check (only for store-made codes)",
                               key=f"scanner_skip_{username}")
        elif mode == CAMERA:
            st.caption("Use bright, even light. Keep every bar and the white margins in focus.")
            photo = st.camera_input("Photograph the barcode", key=f"barcode_photo_{username}")
        else:
            st.caption("Upload a close-up where every bar is visible.")
            photo = st.file_uploader("Barcode photo", type=["png", "jpg", "jpeg"],
                                     key=f"barcode_upload_{username}")
        submitted = st.form_submit_button("Check product", type="primary",
                                          use_container_width=True)

    st.caption("Or try an example")
    columns = st.columns(len(EXAMPLES))
    for column, (label, example) in zip(columns, EXAMPLES):
        column.button(label, key=f"example_{username}_{example}",
                      on_click=load_example, args=(username, example),
                      use_container_width=True)
    return submitted, mode, code, photo, skip


def save_scan(username, user, code, product, level, reasons):
    history = user.setdefault("scan_history", [])
    already = any(h.get("code") == code and h.get("level") == level
                  and h.get("reasons") == reasons for h in history)
    if already:
        st.button("Saved to history", key=f"save_history_{username}", disabled=True)
    elif st.button("Save to history", key=f"save_history_{username}", type="primary"):
        history.append({
            "code": code, "name": product.get("name") or "Unknown product",
            "level": level, "reasons": reasons,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
        })
        db.save_user(username, user)
        st.rerun(scope="fragment")


def show_product(username, user, code, product):
    level, reasons = check_food(product, user)

    show_result(level, reasons)                       # 1. the verdict comes first

    image_url = product.get("image_url")              # 2. then the product
    if image_url:
        picture, details = st.columns([1, 3])
        picture.image(image_url, width=130)
    else:
        details = st.container()
    with details:
        st.subheader(product.get("name") or "Unknown product")
        st.caption(f"Barcode {code}")
        st.markdown("<div class='sb-label' style='margin-top:4px'>Listed allergens</div>",
                    unsafe_allow_html=True)
        st.markdown(allergen_chips(product.get("allergens") or [], user),
                    unsafe_allow_html=True)
        st.markdown(trace_chips(product.get("traces") or [], user),
                    unsafe_allow_html=True)

    c1, c2, c3 = st.columns(3)
    c1.metric("Per 100 g", number_text(product.get("calories_per_100g"), "kcal"))
    c2.metric("Per serving", number_text(product.get("calories_per_serving"), "kcal"))
    c3.metric("Serving size", product.get("serving_size") or "n/a")

    with st.expander("Full ingredients"):
        st.write(product.get("ingredients") or "No ingredients listed.")

    save_col, clear_col = st.columns([1, 1])
    with save_col:
        save_scan(username, user, code, product, level, reasons)
    with clear_col:
        if st.button("Clear result", key=f"clear_result_{username}",
                     use_container_width=True):
            st.session_state.pop(f"scanner_product_{username}", None)
            st.rerun(scope="fragment")


def show_recent_scans(username, user):
    recent = [h for h in user.get("scan_history", []) if h.get("code")][-5:][::-1]
    if not recent:
        return
    labels = {"safe": "Clear", "caution": "Caution", "avoid": "Avoid"}
    with st.expander(f"Recent scans ({len(recent)})"):
        for i, item in enumerate(recent):
            left, recheck, remove = st.columns([4, 1, 1], vertical_alignment="center")
            left.write(f"**{item.get('name', 'Unknown')}** - "
                       f"{labels.get(item.get('level'), 'Unknown')} - {item.get('time', '')}")
            recheck.button("Check again", key=f"recheck_{username}_{i}",
                           on_click=load_example, args=(username, item["code"]),
                           use_container_width=True)
            if remove.button("Remove", key=f"remove_scan_{username}_{i}", use_container_width=True):
                history = user.setdefault("scan_history", [])
                history[:] = [h for h in history if h is not item]
                db.save_user(username, user)
                st.rerun(scope="fragment")

        confirm_key = f"confirm_clear_scans_{username}"
        if st.button("Clear history", key=f"clear_scans_{username}",
                     use_container_width=False):
            st.session_state[confirm_key] = True
        if st.session_state.get(confirm_key):
            st.warning("Remove every saved scan?")
            yes, no = st.columns(2)
            if yes.button("Yes, clear", key=f"clear_scans_yes_{username}",
                           type="primary", use_container_width=True):
                user["scan_history"] = []
                db.save_user(username, user)
                st.session_state.pop(confirm_key, None)
                st.rerun(scope="fragment")
            if no.button("Cancel", key=f"clear_scans_no_{username}",
                          use_container_width=True):
                st.session_state.pop(confirm_key, None)
                st.rerun(scope="fragment")


def show_empty_state():
    st.markdown(
        "<div class='sb-empty'><b>Nothing checked yet</b><br>"
        "Enter a barcode above, or tap an example, to see how a product "
        "matches your profile.</div>",
        unsafe_allow_html=True,
    )


# ------------------------------------------------ developer playground (isolated)
# Everything below runs on made-up data in memory. It never reads or writes the
# signed-in user's profile or scan history.
SCENARIOS = {
    "Allergy match": ({"allergies": ["milk"]}, "oats, whey, honey", ["milk"], "avoid"),
    "Plural allergy name": ({"allergies": ["peanuts"]}, "roasted peanut butter", [], "avoid"),
    "Egg is not eggplant": ({"allergies": ["egg"]}, "eggplant, salt", [], "safe"),
    "Medication interaction": ({"medications": ["Warfarin 5mg"]}, "kale, salt", [], "caution"),
    "Food to avoid": ({"avoid_foods": ["sugar"]}, "oats, sugar, salt", [], "caution"),
    "Allergy beats caution": ({"allergies": ["milk"], "avoid_foods": ["sugar"]},
                              "milk, sugar, cocoa", ["milk"], "avoid"),
    "No data is never safe": ({"allergies": ["milk"]}, "", [], "caution"),
    "Nothing matches": ({"allergies": ["milk"]}, "rice, water, salt", [], "safe"),
}


def comma_list(value):
    return list(dict.fromkeys(p.strip().lower() for p in value.split(",") if p.strip()))


def blank_profile(**fields):
    return {"allergies": [], "medications": [], "avoid_foods": [], **fields}


def show_dev_tools(username):
    with st.container(border=True):
        st.subheader("Developer playground")
        st.caption("Offline tests on made-up data. Your saved profile and history are never touched.")

        if st.button("Run all scenarios", key=f"dev_all_{username}"):
            for name, (profile, ingredients, allergens, expected) in SCENARIOS.items():
                level, _ = check_food({"ingredients": ingredients, "allergens": allergens},
                                      blank_profile(**profile))
                st.write(("PASS" if level == expected else "FAIL")
                         + f" - {name}: expected {expected}, got {level}")
            for code, ok in (("3017620422003", True), ("737628064502", True),
                             ("3017620422004", False)):
                st.write(("PASS" if checksum_ok(code) == ok else "FAIL")
                         + f" - barcode check {code}")

        name = st.selectbox("Start from a scenario", list(SCENARIOS), key=f"dev_pick_{username}")
        profile, ingredients, allergens, expected = SCENARIOS[name]
        profile = blank_profile(**profile)
        prefix = f"dev_{username}_{name}"
        with st.form(prefix):
            cols = st.columns(3)
            allergies = cols[0].text_input("Allergies", ", ".join(profile["allergies"]), key=f"{prefix}_a")
            meds = cols[1].text_input("Medications", ", ".join(profile["medications"]), key=f"{prefix}_m")
            avoid = cols[2].text_input("Foods to avoid", ", ".join(profile["avoid_foods"]), key=f"{prefix}_f")
            text = st.text_area("Ingredients", ingredients, key=f"{prefix}_i")
            listed = st.text_input("Listed allergens", ", ".join(allergens), key=f"{prefix}_l")
            run = st.form_submit_button("Run test")
        if run:
            test_profile = {"allergies": comma_list(allergies), "medications": comma_list(meds),
                            "avoid_foods": comma_list(avoid)}
            level, reasons = check_food({"ingredients": text.lower(), "allergens": comma_list(listed)},
                                        test_profile)
            show_result(level, reasons)
            if test_profile == {k: profile[k] for k in test_profile} \
                    and text == ingredients and comma_list(listed) == allergens:
                st.write(("PASS" if level == expected else "FAIL")
                         + f" - preset expected {expected}, got {level}")


# ---------------------------------------------------------------- main page
def show(username):
    st.markdown(CSS, unsafe_allow_html=True)
    user = db.get_user(username)

    st.subheader("Check a food")
    form_col, info_col = st.columns([3, 2], gap="large")
    with form_col:
        submitted, mode, code, photo, skip = show_barcode_form(username)
    with info_col:
        show_checks_panel(user)

    # Example and "Check again" buttons ask for an automatic lookup.
    auto = st.session_state.pop(f"scanner_autorun_{username}", None)
    if auto:
        submitted, mode, code, photo, skip = True, TYPE, auto, None, True

    result_key = f"scanner_product_{username}"
    if submitted:
        st.session_state.pop(result_key, None)         # never leave an old product on screen
        error = None
        if mode != TYPE:
            if photo is None:
                error = "Take a photo first." if mode == CAMERA else "Choose a barcode photo first."
            else:
                with st.spinner("Reading the barcode in your photo..."):
                    code = read_code_from_photo(photo)
                if not code:
                    error = ("No readable barcode found. Try a sharper close-up, or type the number. "
                             "Photo scanning also needs the barcode reader (pyzbar) installed.")
        if error is None:
            code = normalize_barcode(code)
            error = validate_barcode(code, skip_checksum=(skip and mode == TYPE))
            if error and mode != TYPE:
                error = (f"The photo was read as {code or 'nothing'}, which isn't a valid barcode. "
                         "Try a sharper photo, or type the number.")
        if error:
            st.warning(error)
        else:
            with st.spinner("Finding your product..."):
                product, lookup_status = find_product(code)
            if product is None:
                if lookup_status == "network":
                    st.error("Open Food Facts could not be reached. Check your internet connection "
                             "and try again.")
                else:
                    st.warning("This barcode was not found in Open Food Facts. Check the digits "
                               "or confirm that the product is listed in the database.")
            else:
                st.session_state[result_key] = (code, product)

    result = st.session_state.get(result_key)
    if result:
        st.divider()
        show_product(username, user, result[0], result[1])
    elif not submitted:
        show_empty_state()

    show_recent_scans(username, user)
    st.divider()
    st.markdown(
        f"<div class='sb-fine'>Product data comes from {esc(DATA_SOURCE)} and can be incomplete "
        "or out of date. SafeBite uses a keyword check and may miss things. "
        "Cross-contact warnings are not the same as confirmed ingredients. "
        "Always read the package label and consult a healthcare professional for severe allergies.</div>",
        unsafe_allow_html=True,
    )

    if DEV_TOOLS_ENABLED:
        st.write("")
        if st.toggle("Developer mode", value=False, key=f"scanner_dev_{username}"):
            show_dev_tools(username)