import __future__
from typing import TYPE_CHECKING
from extractors import pfx, zeiglers, phillips, genpet, nan
if TYPE_CHECKING:
    from types import ModuleType


def vendors(vendor: ModuleType=None) -> dict[ModuleType, str]|str:
    """ Map of vendor's to their dropdown <option value="{value}" ...> on the add inventory page. """
    map = {
        pfx: "14123",
        zeiglers: "12750",
        phillips: "12754",
        genpet: "12738",
        nan: "14124"
    }
    if vendor is None:
        return map
    return map[vendor]
