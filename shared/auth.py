"""
Accounts: sign up, sign in, forgot password.

Passwords and recovery codes are never stored as plain text, only as salted
PBKDF2 hashes in data/accounts.json. Do NOT commit that file.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import time

import streamlit as st
from shared import ui

ACCOUNTS_FILE = os.path.join("data", "accounts.json")
USERNAME_RE = re.compile(r"^[a-z0-9_.-]{3,20}$")
MIN_PASSWORD = 8
MAX_FAILS = 5
LOCK_SECONDS = 60
ITERATIONS = 200_000
COMMON_PASSWORDS = {
    "password", "password1", "12345678", "123456789", "1234567890", "qwertyui",
    "qwerty123", "iloveyou", "11111111", "abc12345", "letmein1", "welcome1",
    "admin123", "football1", "monkey123",
}


# ------------------------------------------------------------ storage
def _load():
    if not os.path.exists(ACCOUNTS_FILE):
        return {}
    try:
        with open(ACCOUNTS_FILE, "r") as file:
            return json.load(file)
    except (ValueError, OSError):
        return {}


def _save(accounts):
    os.makedirs(os.path.dirname(ACCOUNTS_FILE), exist_ok=True)
    temp = ACCOUNTS_FILE + ".tmp"
    with open(temp, "w") as file:
        json.dump(accounts, file, indent=2)
    os.replace(temp, ACCOUNTS_FILE)


# ------------------------------------------------------------ hashing
def _hash(secret, salt_hex):
    return hashlib.pbkdf2_hmac("sha256", secret.encode(), bytes.fromhex(salt_hex),
                               ITERATIONS).hex()


def _make(secret):
    salt = secrets.token_hex(16)
    return {"salt": salt, "hash": _hash(secret, salt)}


def _matches(secret, record):
    return hmac.compare_digest(_hash(secret, record["salt"]), record["hash"])


def clean_username(name):
    return (name or "").strip().lower()


def _clean_code(code):
    return re.sub(r"[^A-Z0-9]", "", (code or "").upper())


def _new_recovery_code():
    raw = secrets.token_hex(6).upper()
    return f"{raw[:4]}-{raw[4:8]}-{raw[8:]}"


# ------------------------------------------------------------ rules
def check_password(password, username=""):
    """Returns an error message, or None if the password is acceptable."""
    if len(password) < MIN_PASSWORD:
        return f"Use at least {MIN_PASSWORD} characters."
    if password.lower() in COMMON_PASSWORDS:
        return "That password is too common. Choose something harder to guess."
    if not (any(c.isalpha() for c in password) and any(c.isdigit() for c in password)):
        return "Include at least one letter and one number."
    if username and username in password.lower():
        return "Your password shouldn't contain your username."
    return None


def _locked_message(account):
    remaining = account.get("locked_until", 0) - time.time()
    if remaining > 0:
        return f"Too many attempts. Try again in {int(remaining) + 1} seconds."
    return None


def _register_failure(account):
    account["fails"] = account.get("fails", 0) + 1
    if account["fails"] >= MAX_FAILS:
        account["locked_until"] = time.time() + LOCK_SECONDS
        account["fails"] = 0


# ------------------------------------------------------------ actions
def sign_up(username, password, confirm):
    """Returns (ok, message, recovery_code)."""
    name = clean_username(username)
    if not USERNAME_RE.match(name):
        return False, "Usernames are 3-20 characters: letters, numbers, dot, dash or underscore.", None
    problem = check_password(password, name)
    if problem:
        return False, problem, None
    if password != confirm:
        return False, "The two passwords don't match.", None
    accounts = _load()
    if name in accounts:
        return False, "That username is taken. Try another one.", None
    code = _new_recovery_code()
    accounts[name] = {"password": _make(password), "recovery": _make(_clean_code(code)),
                      "fails": 0, "locked_until": 0}
    _save(accounts)
    return True, "", code


def sign_in(username, password):
    """Returns (ok, message)."""
    name = clean_username(username)
    accounts = _load()
    account = accounts.get(name)
    generic = "Incorrect username or password."
    if account is None:
        _hash(password, "00" * 16)       # spend the same time as a real check
        return False, generic
    locked = _locked_message(account)
    if locked:
        return False, locked
    if _matches(password, account["password"]):
        account["fails"], account["locked_until"] = 0, 0
        _save(accounts)
        return True, ""
    _register_failure(account)
    _save(accounts)
    return False, generic


def reset_password(username, code, new_password, confirm):
    """Returns (ok, message, new_recovery_code)."""
    name = clean_username(username)
    accounts = _load()
    account = accounts.get(name)
    generic = "That username and recovery code don't match."
    if account is None:
        _hash(code or "", "00" * 16)
        return False, generic, None
    locked = _locked_message(account)
    if locked:
        return False, locked, None
    if not _matches(_clean_code(code), account["recovery"]):
        _register_failure(account)
        _save(accounts)
        return False, generic, None
    problem = check_password(new_password, name)
    if problem:
        return False, problem, None
    if new_password != confirm:
        return False, "The two passwords don't match.", None
    new_code = _new_recovery_code()
    account["password"] = _make(new_password)
    account["recovery"] = _make(_clean_code(new_code))
    account["fails"], account["locked_until"] = 0, 0
    _save(accounts)
    return True, "", new_code


# ------------------------------------------------------------ screens
def _go(mode):
    st.session_state["auth_mode"] = mode


def _recovery_file(name, code):
    return (f"SafeBite recovery code\n\nUsername: {name}\nRecovery code: {code}\n\n"
            "Keep this somewhere safe. It is the only way to reset your password.\n")


def _sign_in_screen():
    ui.form_heading("Welcome back", "Sign in to check your food against your profile.")
    with st.form("sign_in_form"):
        username = st.text_input("Username", autocomplete="username")
        password = st.text_input("Password", type="password", autocomplete="current-password")
        go = st.form_submit_button("Sign in", type="primary", use_container_width=True)
    if go:
        ok, message = sign_in(username, password)
        if ok:
            st.session_state.username = clean_username(username)
            st.rerun()
        else:
            st.error(message)
    left, right = st.columns(2)
    left.button("Forgot password?", on_click=_go, args=("forgot",), use_container_width=True)
    right.button("Create an account", on_click=_go, args=("signup",), use_container_width=True)


def _sign_up_screen():
    ui.form_heading("Create your account", "It takes a minute. You'll get a recovery code at the end.")
    with st.form("sign_up_form"):
        username = st.text_input("Username", help="3-20 letters, numbers, . - or _")
        password = st.text_input("Password", type="password",
                                 help=f"At least {MIN_PASSWORD} characters with a letter and a number.")
        confirm = st.text_input("Confirm password", type="password")
        go = st.form_submit_button("Create account", type="primary", use_container_width=True)
    if go:
        ok, message, code = sign_up(username, password, confirm)
        if ok:
            st.session_state["pending_signup"] = (clean_username(username), code)
            st.rerun()
        else:
            st.error(message)
    st.button("I already have an account", on_click=_go, args=("signin",), use_container_width=True)


def _forgot_screen():
    ui.form_heading("Reset your password", "Enter the recovery code you saved when you signed up.")
    with st.form("forgot_form"):
        username = st.text_input("Username")
        code = st.text_input("Recovery code", placeholder="XXXX-XXXX-XXXX")
        password = st.text_input("New password", type="password")
        confirm = st.text_input("Confirm new password", type="password")
        go = st.form_submit_button("Reset password", type="primary", use_container_width=True)
    if go:
        ok, message, new_code = reset_password(username, code, password, confirm)
        if ok:
            st.success("Password updated. Your old recovery code no longer works. "
                       "Save this new one, then sign in.")
            st.code(new_code, language=None)
            st.download_button("Download recovery code", _recovery_file(clean_username(username), new_code),
                               file_name="safebite-recovery-code.txt")
        else:
            st.error(message)
    st.button("Back to sign in", on_click=_go, args=("signin",), use_container_width=True)


def _recovery_screen():
    name, code = st.session_state["pending_signup"]
    ui.form_heading("Save your recovery code", "This is the only way to reset your password. It won't be shown again.")
    st.code(code, language=None)
    st.download_button("Download as a file", _recovery_file(name, code),
                       file_name="safebite-recovery-code.txt")
    saved = st.checkbox("I've saved my recovery code")
    if st.button("Continue to SafeBite", type="primary", disabled=not saved, use_container_width=True):
        del st.session_state["pending_signup"]
        st.session_state.username = name
        st.rerun()


def show_page():
    """The whole signed-out screen."""
    st.session_state.setdefault("auth_mode", "signin")
    left, right = st.columns([1, 1], gap="large")
    with left:
        st.markdown(ui.hero_html(), unsafe_allow_html=True)
    with right:
        if "pending_signup" in st.session_state:
            _recovery_screen()
        elif st.session_state["auth_mode"] == "signup":
            _sign_up_screen()
        elif st.session_state["auth_mode"] == "forgot":
            _forgot_screen()
        else:
            _sign_in_screen()