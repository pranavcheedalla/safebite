# 🥗 SafeBite

Track your allergies and medications, scan food barcodes, and get warned when a food might not be safe for you. Also tracks daily calories.

> Student project. Not medical advice.

## Who owns what

| Tab | File | Owner |
|---|---|---|
| Profile + Alerts | `features/profile.py` | Audrina |
| Food Scanner | `features/scanner.py` | Pranav |
| Calorie Tracker | `features/calories.py` | Vedanth |
| Medical Files (stretch) | `features/medical_files.py` | ________ |

**Shared code** lives in `shared/`. Ask the group before changing it, since everyone depends on it:
- `shared/barcode.py`: `lookup_barcode()` and `read_barcode_from_image()`
- `shared/db.py`: `get_user()` and `save_user()` to load and save a user's data
- `shared/interactions.py`: the food–medication interaction list
- `shared/emergency.py`: emergency keyword rules (checked before the AI on every chat message)

## First-time setup

1. Install [Python 3.10+](https://www.python.org/downloads/) and [Git](https://git-scm.com/downloads).
2. Clone the repo and go into it:
```
   git clone https://github.com/pranavcheedalla/safebite.git
   cd safebite
```
3. Install the packages:
```
   pip install -r requirements.txt
```
4. *(Optional, for camera barcode scanning)* Install zbar:
   - Mac: `brew install zbar`
   - Windows: usually works without this step
   - Linux: `sudo apt install libzbar0`

   If this doesn't work, the app still runs. You'll just need to type barcodes instead of scanning them.
5. Run the app:
```
   streamlit run app.py
```
   It opens in your browser. Create an account with your email and verify it using the link sent to your inbox.

## Supabase setup (email auth and profile storage)

The app uses Supabase Auth for accounts and a Postgres table for each user's profile.
Do not use real sensitive health data in this student-project demo.

1. Create a Supabase project. In **Authentication → Providers**, enable Email and require email confirmation.
2. In **Authentication → URL Configuration**, set the Site URL to your app URL. For local development, use `http://localhost:8501`; add the local URL and your deployed Streamlit URL to the allowed redirect URLs.
3. In the Supabase SQL Editor, run [`supabase/schema.sql`](./supabase/schema.sql). It creates the profile table and row-level security rules. Do not disable RLS.
4. If you configure custom SMTP and customize the email templates, use these token-hash callback links:
   - Confirm signup: `<a href="{{ .RedirectTo }}/?token_hash={{ .TokenHash }}&amp;type=email">Confirm email</a>`
5. Add the project URL and **anon/public key** to `.streamlit/secrets.toml` for local use:
```
   [supabase]
   url = "https://your-project.supabase.co"
   anon_key = "your-supabase-anon-public-key"
   site_url = "http://localhost:8501"
```
   In Streamlit Community Cloud, add the same `[supabase]` values under **App settings → Secrets**, setting `site_url` to the deployed app URL. Never use or expose the Supabase `service_role` key.
6. Configure an email sender in Supabase if you need verification emails delivered reliably to users outside the project team.

Existing local usernames and passwords are not migrated. Each demo user should create a new account. Supabase settings are required to run the app; do not commit `.streamlit/secrets.toml`.

**Calorie Tracker setup:** food lookup uses Gemini to estimate nutrition and typical ingredients. Foods whose name or typical ingredients match the user's allergies are flagged before they can be logged. These are AI estimates and may be inaccurate, so they are a helpful warning, not a medical safety check; use the Food Scanner for packaged products and always read the label.
1. Get an API key from [Google AI Studio](https://aistudio.google.com/apikey).
2. Add it to `.streamlit/secrets.toml`:
```
   GEMINI_API_KEY = "..."
```
3. **Never commit this file.** The app reads this key only for Gemini food lookup.

**Test barcodes:** `3017620422003` (Nutella), `737628064502` (Thai peanut noodles).

## How to work without breaking each other's code

Always work on your own branch, never directly on `main`.

```
git checkout main
git pull                          # get everyone's latest code
git checkout -b pranav-scanner    # make your branch (only the first time)

# ...edit your file, test with streamlit
