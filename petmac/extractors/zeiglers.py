import csv
import sys
from pathlib import Path


EXPECTED_HEADERS = ["Item ID", "Description", "UPC", "Unit Price", "Quantity Ordered", "Quantity Shipped", "Ext Amount"]

def extract(csv_path: Path) -> None:
	out_path = csv_path.with_name(f"--[EXTRACTED, Zeiglers]--{csv_path.stem}.csv")

	with open(str(csv_path), "r", encoding="utf-8") as in_file, open(str(out_path), "w", encoding="utf-8", newline="") as out_file:
		reader = csv.reader(in_file)
		writer = csv.writer(out_file)
		
		writer.writerow(["Item ID", "Description", "UPC", "Unit Price", "Ordered", "Shipped", "Ext Amount"])

		header_found = False
		for row in reader:
			if not header_found:
				if len(row) < len(EXPECTED_HEADERS):
					continue  # not data row
				if not all(x == y for x, y in zip(row, EXPECTED_HEADERS)):
					continue  # keep looking for header row
				header_found = True
			else:
				# once the header if found, we simply output all remaining (data) rows
				writer.writerow(row)


if __name__ == "__main__":
	extract(Path(sys.argv[1]))
