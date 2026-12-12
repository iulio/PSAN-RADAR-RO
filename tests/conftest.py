"""Shared test configuration; production authentication remains enabled by default."""

import os

os.environ.setdefault("AUTH_REQUIRED", "false")
