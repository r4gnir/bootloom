"""GRUB superuser password helper (PBKDF2-HMAC-SHA512, format used by grub-mkpasswd-pbkdf2)."""
import getpass
import hashlib
import os

DEFAULT_ITER = 100000
SALT_LEN = 64
HASH_LEN = 64


def make_hash(password, iterations=DEFAULT_ITER, salt=None):
    if not password:
        raise ValueError("empty password")
    salt = salt if salt is not None else os.urandom(SALT_LEN)
    dk = hashlib.pbkdf2_hmac("sha512", password.encode("utf-8"), salt, iterations, HASH_LEN)
    return f"grub.pbkdf2.sha512.{iterations}.{salt.hex().upper()}.{dk.hex().upper()}"


def verify(password, encoded):
    parts = encoded.split(".")
    if len(parts) != 6 or parts[:3] != ["grub", "pbkdf2", "sha512"]:
        return False
    iterations, salt, want = int(parts[3]), bytes.fromhex(parts[4]), parts[5]
    got = hashlib.pbkdf2_hmac("sha512", password.encode("utf-8"), salt, iterations, len(want) // 2).hex().upper()
    return got == want.upper()


def ask_password(prompt=getpass.getpass):
    for _ in range(3):
        try:
            a = prompt("New GRUB password: ")
        except EOFError:
            raise ValueError("no terminal to ask for a password; use --password-file")
        if len(a) < 8:
            print("Use at least 8 characters.")
            continue
        if prompt("Repeat password: ") != a:
            print("They do not match.")
            continue
        return a
    raise ValueError("no valid password entered")


def grub_d_script(user, encoded):
    """Contents of /etc/grub.d/01_bootloom_password (root-only; the hash is a hash, not the password)."""
    return f"""#!/bin/sh
# bootloom: GRUB superuser. Locks the 'e' (edit) and 'c' (console) keys.
# Generated: use `bootloom password` to change it, `bootloom uninstall` to remove it.
cat <<'EOF_BOOTLOOM'
set superusers="{user}"
password_pbkdf2 {user} {encoded}
EOF_BOOTLOOM
"""
