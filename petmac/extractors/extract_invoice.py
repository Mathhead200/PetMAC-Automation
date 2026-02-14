import __future__
import sys
from pathlib import Path
from tkinter import Tk, messagebox
from typing import TYPE_CHECKING
import pdfplumber
from . import pfx, zeiglers, phillips, genpet, nan
if TYPE_CHECKING:
	from types import ModuleType


def determine_module(in_path: Path) -> ModuleType:
	if in_path.suffix == ".csv":
		return zeiglers

	if in_path.suffix == ".html":
		return phillips

	if in_path.suffix == ".pdf":
		with pdfplumber.open(str(in_path)) as pdf:
			text = { word["text"] for word in pdf.pages[0].extract_words() }
			for module in [pfx, genpet, nan]:
				if set(module.EXPECTED_HEADERS) <= text:
					return module
	
	return None


def main():
	try:
		in_path = Path(sys.argv[1])
		module = determine_module(in_path)
		if module is None:
			raise ValueError("Could not determine invoice type. Was this file saved as the correct format? Did the distributor's invoice format change?")
		module.extract(in_path)

	except:
		ex_type, ex, _ = sys.exc_info()
		root = Tk()
		root.withdraw()
		messagebox.showerror(str(ex_type), str(ex))

if __name__ == "__main__":
	main()
