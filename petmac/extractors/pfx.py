import csv
import math
import re
import sys
from copy import copy
from pathlib import Path
from statistics import stdev
import pdfplumber
from tqdm import tqdm
from .util import Extract, Rect, distSq
from ..util import _assert, _check, eq, le

EXPECTED_HEADERS = ["LINE", "ITEM", "DESCRIPTION", "UPC", "ORD", "SHP", "LIST", "NET"]

def extract(pdf_path: Path) -> None:
	out_path = pdf_path.with_name(f"--[EXTRACTED, PFX]--{pdf_path.stem}.csv")

	line_numbers: list[Extract] = []
	description_texts: list[Extract] = []
	upcs: list[Extract] = []
	ordered: list[Extract] = []
	shipped: list[Extract] = []
	net_prices: list[Extract] = []

	with pdfplumber.open(str(pdf_path)) as pdf:
		for page_num, page in tqdm(enumerate(pdf.pages), "Reading PDF"):
			words = page.extract_words()
			
			# First, find reference headers
			headers = { text: None for text in EXPECTED_HEADERS }

			for word in words:
				text = word["text"]
				if text in headers:
					# print(page_num, word)  # DEBUG
					_assert(headers[text] is None, f"'{text}' should only appear once per page ({page_num}): {word}")
					headers[text] = Rect(word)
			for text in headers:
				_assert(headers[text] is not None, f"Missing '{text}' on page {page_num}")

			NO = None
			for word in words:
				text = word["text"]
				if text == "NO":
					if NO is None:
						NO = Rect(word)
					else:
						# keep closest 'NO' to line
						print(f"Warning: Found another 'NO' on page {page_num}:", word)
						NO_2 = Rect(word)
						LINE = headers["LINE"]
						if distSq(NO_2, LINE) < distSq(NO, LINE):
							NO = NO_2
			_assert(NO is not None, f"Missing 'NO' on page {page_num}")

			PRICE_1, PRICE_2 = None, None

			for word in words:
				if word["text"] == "PRICE":
					wrect = Rect(word)
					if headers["NET"].x1 < wrect.x0:
						_assert(PRICE_2 is None, f"'PRICE' should only appear once after 'NET': {word}")
						PRICE_2 = wrect
					else:
						_assert(PRICE_1 is None, f"'PRICE' should only appear once before 'NET': {word}")
						PRICE_1 = wrect
			_assert(PRICE_1 is not None, "Missing 'PRICE' before 'NET")
			_assert(PRICE_2 is not None, "Missing 'PRICE' after 'NET'")

			LINE_NO = headers["LINE"] + NO  # merged
			ITEM_AND_DESCRIPTION = headers["ITEM"] + headers["DESCRIPTION"]  # merged 
			UPC = headers["UPC"]
			ORD_SHP = headers["ORD"] + headers["SHP"]  # merged
			LIST_PRICE = headers["LIST"] + PRICE_1     # merged
			NET_PRICE = headers["NET"] + PRICE_2       # merged

			# One the last page, the table stops at "Note:"
			TABLE_STOP = math.inf
			for word in words:
				text = word
				wrect = Rect(word)
				if text == "Note:" and wrect.y0 >= LINE_NO.y1:
					TABLE_STOP = word["top"]
					break

			# Now find all values under the reference headers
			for word in words:
				text = word["text"]
				wrect = Rect(word)
				
				# line_numbers
				if re.fullmatch(r"\d+", text) and wrect.x0 <= LINE_NO.x and LINE_NO.y1 <= wrect.y0 and wrect.y1 <= TABLE_STOP:
					line_numbers.append(Extract(text, page_num, wrect))

				# upcs
				if re.fullmatch(r"\d+", text) and le(wrect.x0, UPC.x0, wrect.x1) and UPC.y1 <= wrect.y0 and wrect.y1 <= TABLE_STOP:
					upcs.append(Extract(text, page_num, wrect))
					continue

				# ordered & shipped
				m = re.fullmatch(r"(\d+)/(\d+)", text)
				if m:
					# print("Potential shipped:", text)  # DEBUG
					if le(ORD_SHP.x0, wrect.x, ORD_SHP.x1) and ORD_SHP.y1 <= wrect.y0 and wrect.y1 <= TABLE_STOP:
						ordered.append(Extract(m.group(1), page_num, wrect))
						shipped.append(Extract(m.group(2), page_num, wrect))
						continue
					else:
						pass  # print(" -- Rejected:", word)
				
				# net prices
				if re.fullmatch(r"\d*\.\d\d", text) and le(LIST_PRICE.x1, wrect.x0, NET_PRICE.x1) and NET_PRICE.y1 <= wrect.y0 and wrect.y1 <= TABLE_STOP:
					net_prices.append(Extract(text, page_num, wrect))
					continue
			
			for word in words:
				text = word["text"]
				wrect = Rect(word)

				# descriptions
				if le(LINE_NO.x1, wrect.x, UPC.x0) and wrect.y0 >= ITEM_AND_DESCRIPTION.y1:
					description_texts.append(Extract(text, page_num, wrect))

	# make sure data was extracted in the correct order
	line_numbers = sorted(line_numbers)
	upcs = sorted(upcs)
	ordered = sorted(ordered)
	shipped = sorted(shipped)
	net_prices = sorted(net_prices)
	_L = (len(line_numbers), len(upcs), len(ordered), len(shipped), len(net_prices))
	_assert(eq(*_L), f"Ragged data table: {_L}")

	# cluster description by item number positions
	EPSILON = ""
	descriptions: list[Extract|str] = [EPSILON for _ in line_numbers]
	for extract in description_texts:
		# linear search for the correct line_number to associate this description (word) with
		for i, line_no in reversed([*enumerate(line_numbers)]):
			if extract.page_num != line_no.page_num:
				continue  # this line is on the wrong page
			if extract.rect.y1 < line_no.rect.y0:
				continue  # not there yet
			# print(line_no, line_no.rect.y0, ":", extract, extract.rect.y1)  # DEBUG
			break  # found it!
		if descriptions[i] is EPSILON:
			descriptions[i] = extract
		else:
			descriptions[i] += extract
	_check(not any(x is EPSILON for x in descriptions), "Warning: unable to extract descriptions for some line items!")
	
	# remove garbage text from last description
	text = str(descriptions[-1])
	idx = text.rfind("Delivery Charge")
	if _check(idx >= 0, "Warning: unable to find 'Delivery Charge' under 'ITEM...DESCRPTION'"):
		descriptions[-1].text = [text[0:idx - 1]]

	# parsing data to help debug output and failed parses
	page_nums = []
	avg_ys = []
	errors = []
	for extracts in zip(line_numbers, descriptions, upcs, ordered, shipped, net_prices):
		n = [extract.page_num for extract in extracts if isinstance(extract, Extract)]
		_assert(eq(*n), "Parsing error: page_num inconsistancy")
		page_nums.append(n[0])

		y = [extract.rect.y0 for extract in extracts if isinstance(extract, Extract)]
		avg_ys.append(sum(y) / len(y))
		errors.append(stdev(y))

	with open(str(out_path), "w", encoding="utf-8", newline="") as file:
		writer = csv.writer(file)
		writer.writerow(["Line no.", "Item and Description", "UPC", "Ordered", "Shipped", "Unit Price", "[[Page]]", "[[Avg. y]]", "[[Error]]"])
		for row in tqdm(zip(line_numbers, descriptions, upcs, ordered, shipped, net_prices, page_nums, avg_ys, errors), "Writing CSV"):
			writer.writerow(row)
	
	print("Done.")


if __name__ == "__main__":
	extract(Path(sys.argv[1]))
