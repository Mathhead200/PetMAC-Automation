import csv
import sys
from pathlib import Path
import cssselect  # Used internally by lxml. Importing here explicitly just to make sure it's installed and is logged as a dependancy.
from lxml import html
from ..util import _assert

# ============================================================================================================= #
#  TODO QUESTION: It's unclear if the Phillip's "Sell Price" the unit price, or total price for the line item.  #
# ============================================================================================================= #


HEADER_MAP = dict(zip(
	# Phillips-style HTML headings
	["Description", "UOM", "UPC", "Item Number", "Est. Ship Date", "Qty. Back Ordered", "Qty Ordered", "Qty Shipped", "Sell Price", "Warehouse"],
	
	# Extracted-style CSV headings
	["Description", "UOM", "UPC", "Item Number", "Est. Ship Date", "Qty. Back Ordered", "Ordered",     "Shipped",     "Unit Price", "Warehouse"]
))

def extract(html_path: Path) -> None:
	out_path = html_path.with_name(f"--[EXTRACTED, Phillips]--{html_path.stem}.csv")

	document = html.parse(str(html_path))
	table = document.getroot().cssselect("#orderItemsTable")[0]
	headers = [th.text_content().strip() for th in table.cssselect("thead th")]
	rows = table.cssselect("tbody tr")
	data = [
		[td.text_content().strip() for td in row.cssselect("td")]
		for row in rows
	]

	with open(str(out_path), "w", encoding="utf-8", newline="") as file:
		writer = csv.writer(file)
		writer.writerow([*HEADER_MAP.values()])
		for html_row in data:
			csv_row = []
			for h_phil in HEADER_MAP:
				i = headers.index(h_phil)
				_assert(i >= 0, f"Missing header '{h_phil}'")
				csv_row.append(html_row[i])
			writer.writerow(csv_row)


if __name__ == "__main__":
	extract(Path(sys.argv[1]))