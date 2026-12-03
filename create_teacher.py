"""
create_teacher.py
=================
Create a teacher login from the terminal.

Usage:
    python create_teacher.py
    python create_teacher.py --email teacher@school.com
"""

from __future__ import annotations

import argparse
import getpass

from auth import create_teacher
from database import create_tables


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a Student Hub teacher account.")
    parser.add_argument("--email", help="Teacher email address")
    args = parser.parse_args()

    create_tables()

    email = args.email or input("Enter teacher email: ").strip()
    password = getpass.getpass("Create teacher password (min 8 characters): ")
    confirm = getpass.getpass("Confirm password: ")

    if password != confirm:
        print("Passwords do not match.")
        return

    success, message = create_teacher(email, password)
    print(message)


if __name__ == "__main__":
    main()
