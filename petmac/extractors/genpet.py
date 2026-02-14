import csv
import math
import re
import sys
from copy import copy
from pathlib import Path
from statistics import stdev
import pdfplumber
from tqdm import tqdm
from .util import Extract, Rect
from ..util import _assert, _check, eq, le, lt

# ================================================================ #
#  TODO: No UPC are included in GenPet PDF files. How to resolve?  #
# ================================================================ #

EXPECTED_HEADERS = ["Qty", "Code/SKU", "Product", "Name", "Price"]

def extract(pdf_path: Path) -> None:
	out_path = pdf_path.with_name(f"--[EXTRACTED, GenPet]--{pdf_path.stem}.csv")

	quantities: list[Extract] = []
	skus: list[Extract] = []
	product_name_texts: list[Extract] = []
	prices: list[Extract] = []
	totals: list[Extract] = []

	with pdfplumber.open(str(pdf_path)) as pdf:
		for page_num, page in tqdm(enumerate(pdf.pages), "Reading PDF"):
			words = page.extract_words()
			
			# First, find reference headers
			headers = { text: None for text in EXPECTED_HEADERS }

			for word in words:
				text = word["text"]
				if text in headers:
					# print(page_num, word)  # DEBUG
					_assert(headers[text] is None, f"'{text}' should only appear once: {word}")
					headers[text] = Rect(word)
			for text in headers:
				_assert(headers[text] is not None, f"Missing '{text}'")

			Qty = headers["Qty"]
			Code_SKU = headers["Code/SKU"]
			Product_Name = headers["Product"] + headers["Name"]  # merged
			Price = headers["Price"]
			Total = None
			
			for word in words:
				text = word["text"]
				wrect = Rect(word)
				if text == "Total" and le(Price.y0, wrect.y, Price.y1):
					_assert(Total is None, f"'{text}' should only appear once: {word}")
					Total = Rect(word)
			_assert(Total is not None, "Missing 'Total'")

			# "Comments" appears near the bottom of the table.
			TABLE_STOP = math.inf
			for word in words:
				text = word["text"]
				wrect = Rect(word)
				if text == "Comments" and wrect.y0 >= Qty.y1:
					_check(TABLE_STOP is not math.inf, "Warning: 'Comments' appears multiple times")
					TABLE_STOP = wrect.y0
					break

			# Now find all values under the reference headers
			for word in words:
				text = word["text"]
				wrect = Rect(word)
				
				# quantity
				if re.fullmatch(r"\d+", text) and wrect.x <= Qty.x1 and Qty.y1 <= wrect.y0 and wrect.y1 <= TABLE_STOP:
					quantities.append(Extract(text, page_num, wrect))
					continue

				# skus
				if re.fullmatch(r"\w+", text) and le(Code_SKU.x0, wrect.x, Product_Name.x0) and Code_SKU.y1 <= wrect.y0 and wrect.y1 <= TABLE_STOP:
					skus.append(Extract(text, page_num, wrect))
					continue

				# prices
				m = re.fullmatch(r"\$(\d*\.\d\d)", text)
				if m and le(Product_Name.x1, wrect.x, Price.x1) and Price.y1 <= wrect.y0 and wrect.y1 <= TABLE_STOP:
					prices.append(Extract(m.group(1), page_num, wrect))
					continue
				
				# totals
				m = re.fullmatch(r"\$(\d*\.\d\d)", text)
				if m and le(Price.x1, wrect.x, Total.x1) and Total.y1 <= wrect.y0 and wrect.y1 <= TABLE_STOP:
					totals.append(Extract(text, page_num, wrect))
					continue

			for word in words:
				text = word["text"]
				wrect = Rect(word)
				
				# descriptions
				if lt(Code_SKU.x1, wrect.x, Price.x0) and lt(Product_Name.y1, wrect.y0, TABLE_STOP):
					product_name_texts.append(Extract(text, page_num, wrect))

	# make sure data was extracted in the correct order
	quantities = sorted(quantities)
	skus = sorted(skus)
	prices = sorted(prices)
	totals = sorted(totals)
	_L = (len(quantities), len(skus), len(prices))
	# print("quantities:", *quantities)  # DEBUG
	# print("skus:", *skus)              # DEBUG
	# print("prices:", *prices)          # DEBUG
	_assert(eq(*_L), f"Ragged data table: {_L}")

	# remove extra totals, e.g. Subtotal, Shipping, Tax, Grand total
	totals = totals[:len(skus)]
	_assert(len(totals) == len(skus), f"Not enough 'Total's: expected {len(skus)}, found {len(totals)}")

	# cluster description by SKU positions
	EPSILON = ""
	product_names: list[Extract|str] = [EPSILON for _ in skus]
	for extract in product_name_texts:
		# linear search for the correct line_number to associate this description (word) with
		for i, sku in reversed([*enumerate(skus)]):
			if extract.page_num != sku.page_num:
				continue  # this SKU is on the wrong page
			if extract.rect.y1 < sku.rect.y0:
				continue  # not there yet
			# print(line_no, line_no.rect.y0, ":", extract, extract.rect.y1)  # DEBUG
			break  # found it!
		if product_names[i] is EPSILON:
			product_names[i] = extract
		else:
			product_names[i] += extract
	_check(not any(x is EPSILON for x in product_names), "Warning: unable to extract Product Name for some line items!")

	# parsing data to help debug output and failed parses
	page_nums = []
	avg_ys = []
	errors = []
	for extracts in zip(quantities, skus, product_names, prices, totals):
		n = [extract.page_num for extract in extracts if isinstance(extract, Extract)]
		_assert(eq(*n), "Parsing error: page_num inconsistancy")
		page_nums.append(n[0])

		y = [extract.rect.y0 for extract in extracts if isinstance(extract, Extract)]
		avg_ys.append(sum(y) / len(y))
		errors.append(stdev(y))

	with open(str(out_path), "w", encoding="utf-8", newline="") as file:
		writer = csv.writer(file)
		writer.writerow(["Shipped", "Code/SKU", "UPC", "Product Name", "Unit Price", "Total", "[[Page]]", "[[Avg. y]]", "[[Error]]"])
		for row in tqdm(zip(quantities, skus, ["" for _ in skus], product_names, prices, totals, page_nums, avg_ys, errors), "Writing CSV"):
			writer.writerow(row)
	
	print("Done.")


if __name__ == "__main__":
	extract(Path(sys.argv[1]))
