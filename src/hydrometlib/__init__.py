from importlib.metadata import PackageNotFoundError, version

from hydrometlib import cosmos, evapotranspiration, meteorology, solar

try:
    __version__ = version("hydrometlib")
except PackageNotFoundError:
    __version__ = "unknown"

__all__ = ["cosmos", "evapotranspiration", "meteorology", "solar"]
