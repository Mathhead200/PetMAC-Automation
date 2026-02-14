import csv
import petmac.data.products
from importlib import resources
from tqdm import tqdm

def upcs(tdqm_desc: str=None) -> dict[str, str]:
	""" Get UPC map which maps each product's "retailer_product__product__upc" field to it's "id" field. """
	result = {}
	files = resources.files(petmac.data.products)  # trversable, may be virtual
	with resources.as_file(files) as products:  # convert to real dir for glob
		files = products.glob("*.csv")
		files = sorted(files)
		if tdqm_desc is not None:
			files = tqdm(files, desc=tdqm_desc)
		for file in files:
			with open(file, "r", encoding="utf-8") as f:
				reader = csv.DictReader(f)
				for row in reader:
					upc = row["retailer_product__product__upc"].strip()
					if upc is None or len(upc) == 0:
						continue  # skip products with no known UPC
					result[upc] = row["id"].strip()
	return result

if __name__ == "__main__":
	upcs = upcs(tdqm_desc="Loading Products")
	print("#items:", len(upcs))
	for i, item in enumerate(upcs.items()):
		if i >= 10: break
		print(item)
