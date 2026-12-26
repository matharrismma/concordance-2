"""The engine's HTTP doors, one module per topic. Importing this package fills routing.TABLE."""
from . import ask, check, family, fellowship, bank, find, keep, node, word  # noqa: F401 — imported for their @route registrations
