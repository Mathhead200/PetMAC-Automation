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

EXPECTED_HEADERS = ["Desciption", "UPC", "Ord...", "B/O", "Ship...", "Units", "Rate"]

def extract(pdf_path: Path) -> None:
	out_path = pdf_path.with_name(f"--[EXTRACTED, NAN]--{pdf_path.stem}.csv")

	item_codes: list[Extract] = []
	description_texts: list[Extract] = []
	upcs: list[Extract] = []
	ordered: list[Extract] = []
	shipped: list[Extract] = []
	rates: list[Extract] = []
	amounts: list[Extract] = []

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

			Amount_ = []
			Item_ = []
			Code_1, Code_2 = None, None

			for word in words:
				text = word["text"]
				wrect = Rect(word)
				if text == "Item":
					Item_.append(wrect)
				if text == "Amount":
					Amount_.append(wrect)
				if text == "Code":
					if wrect.x1 < headers["Desciption"].x0:
						_assert(Code_1 is None, f"'Code' should only appear once before 'Desciption': {word}")
						Code_1 = wrect
					else:
						_assert(Code_2 is None, f"'Code' should only appear once after 'Desciption': {word}")
						Code_2 = wrect
			_assert(Code_1 is not None, "Missing 'Code' before 'Desciption'")
			_assert(Code_2 is not None, "Missing 'Code' after 'Desciption'")
			_assert(len(Item_) == 2, f"Expected exactly 2 instances of 'Item': {len(Item_)}")
			_check(len(Amount_) == 2, f"Expected exactly 2 instances of 'Amount': {len(Amount_)}")
			Item_1, Item_2 = sorted(Item_, key=lambda rect: rect.x0)
			Amount = min(Amount_, key=lambda rect: rect.y1)

			Item_Code = Item_1 + Code_1
			Item_Desciption = Item_2 + headers["Desciption"]
			UPC_Code = headers["UPC"] + Code_2
			Ord = headers["Ord..."]
			BO = headers["B/O"]
			Ship = headers["Ship..."]
			Units = headers["Units"]
			Rate = headers["Rate"]

			# "Subtotal" appears near the bottom of the table.
			TABLE_STOP = math.inf
			for word in words:
				text = word["text"]
				wrect = Rect(word)
				if text == "Subtotal" and wrect.y0 >= Rate.y1:
					_check(TABLE_STOP is not math.inf, "Warning: 'Subtotal' appears multiple times")
					TABLE_STOP = wrect.y0
					break

			# Now find all values under the reference headers
			for word in words:
				text = word["text"]
				wrect = Rect(word)
				
				# item code
				if re.fullmatch(r"\d+", text) and wrect.x < Item_Desciption.x0 and Item_Code.y1 <= wrect.y0 and wrect.y1 < TABLE_STOP:
					item_codes.append(Extract(text, page_num, wrect))
					continue

				# UPC code
				left = Item_Desciption.x1 + (UPC_Code.x0 - Item_Desciption.x1) * 0.9
				if re.fullmatch(r"\d+", text) and lt(left, wrect.x0, Ord.x0) and UPC_Code.y1 <= wrect.y0 and wrect.y1 < TABLE_STOP:
					upcs.append(Extract(text, page_num, wrect))
					continue

				# Ord...
				if re.fullmatch(r"\d+", text) and le(Ord.x0, wrect.x, BO.x0) and Ord.y1 <= wrect.y0 and wrect.y1 < TABLE_STOP:
					ordered.append(Extract(text, page_num, wrect))
					continue
				
				# Ship...
				if re.fullmatch(r"\d+", text) and le(Ship.x0, wrect.x, Units.x0) and Ship.y1 <= wrect.y0 and wrect.y1 < TABLE_STOP:
					shipped.append(Extract(text, page_num, wrect))
					continue
				
				# Rates
				if re.fullmatch(r"\d*\.\d\d", text) and lt(Units.x1, wrect.x0, Amount.x0) and Rate.y1 <= wrect.y0 and wrect.y1 < TABLE_STOP:
					rates.append(Extract(text, page_num, wrect))
					continue

				# Amounts
				if re.fullmatch(r"\d*\.\d\d", text) and Amount.x0 <= wrect.x0 and Amount.y1 <= wrect.y0 and wrect.y1 < TABLE_STOP:
					amounts.append(Extract(text, page_num, wrect))
					continue

			for word in words:
				text = word["text"]
				wrect = Rect(word)
				
				# descriptions
				if lt(Item_Code.x1, wrect.x0, UPC_Code.x0) and lt(Item_Desciption.y1, wrect.y0, TABLE_STOP):
					description_texts.append(Extract(text, page_num, wrect))

	# make sure data was extracted in the correct order
	item_codes = sorted(item_codes)
	upcs = sorted(upcs)
	ordered = sorted(ordered)
	shipped = sorted(shipped)
	rates = sorted(rates)
	amounts = sorted(amounts)
	_L = (len(item_codes), len(upcs), len(ordered), len(shipped), len(rates), len(amounts))
	# print("item_codes:", *item_codes)  # DEBUG
	# print("upcs:", *upcs)              # DEBUG
	# print("ordered:", *ordered)        # DEBUG
	# print("shipped:", *shipped)        # DEBUG
	# print("amounts:", *amounts)        # DEBUG
	_assert(eq(*_L), f"Ragged data table: {_L}")

	# cluster description by SKU positions
	EPSILON = ""
	descriptions: list[Extract|str] = [EPSILON for _ in upcs]
	for extract in description_texts:
		# linear search for the correct line_number to associate this description (word) with
		for i, upc in reversed([*enumerate(upcs)]):
			if extract.page_num != upc.page_num:
				continue  # this SKU is on the wrong page
			if extract.rect.y1 < upc.rect.y0:
				continue  # not there yet
			# print(line_no, line_no.rect.y0, ":", extract, extract.rect.y1)  # DEBUG
			break  # found it!
		if descriptions[i] is EPSILON:
			descriptions[i] = extract
		else:
			descriptions[i] += extract
	_check(not any(x is EPSILON for x in descriptions), "Warning: unable to extract Product Name for some line items!")

	# parsing data to help debug output and failed parses
	page_nums = []
	avg_ys = []
	errors = []
	for extracts in zip(item_codes, descriptions, upcs, ordered, shipped, rates, amounts):
		n = [extract.page_num for extract in extracts if isinstance(extract, Extract)]
		_assert(eq(*n), "Parsing error: page_num inconsistancy")
		page_nums.append(n[0])

		y = [extract.rect.y0 for extract in extracts if isinstance(extract, Extract)]
		avg_ys.append(sum(y) / len(y))
		errors.append(stdev(y))

	with open(str(out_path), "w", encoding="utf-8", newline="") as file:
		writer = csv.writer(file)
		writer.writerow(["Item Code", "Item Description", "UPC", "Ordered", "Shipped", "Unit Price", "Total", "[[Page]]", "[[Avg. y]]", "[[Error]]"])
		for row in tqdm(zip(item_codes, descriptions, upcs, ordered, shipped, rates, amounts, page_nums, avg_ys, errors), "Writing CSV"):
			writer.writerow(row)
	
	print("Done.")


if __name__ == "__main__":
	extract(Path(sys.argv[1]))
