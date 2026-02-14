import __future__
import csv
import json
import sys
import time
import petmac.data
from importlib import resources
from pathlib import Path
from tkinter import Tk, messagebox
from typing import TYPE_CHECKING
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys  # Keyboard keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait
from selenium.webdriver.chrome.options import Options
from tqdm import tqdm
from . import upcs, vendors
from ..extractors import pfx, zeiglers, phillips, genpet, nan
from ..util import _assert, _check
if TYPE_CHECKING:
	from types import ModuleType


def execute(extracted_csv: Path, vendor: ModuleType=None) -> None:
	# unique output filename by appending (1), (2), ... if needed.
	n = 0
	out_path = extracted_csv.with_name(f"[Report]{extracted_csv.stem}.csv")
	while out_path.exists():
		n += 1
		out_path = extracted_csv.with_name(f"[Report({n})]{extracted_csv.stem}.csv")

	# set up some variables
	upc_map = upcs("Loading Product Inventory")
	vendor = vendors(vendor) if vendor is not None else None
	report = []  # output log

	# get login credentials
	login = resources.files(petmac.data).joinpath(".etailpet_login.json")
	with resources.as_file(login) as filename:
		with open(filename, "r", encoding="utf-8") as file:
			login = json.load(file)
			username = login["username"]
			password = login["password"]

	with open(str(extracted_csv), "r", encoding="utf-8") as file:
		reader = csv.DictReader(file)

		# Open browser
		options = Options()
		options.add_experimental_option("detach", True)  # So browser stays open when Robot is done
		driver = webdriver.Chrome(options=options)
		# driver.get(f"https://petmac.etailpet.com/retailer/store-products/{next(iter(upc_map.values()))}/view/inventory/")  # view random item so we can log in
		driver.get("https://petmac.etailpet.com/retailer/catalog/list/")

		def wait_for(*locators):
			for locator in locators:
				WebDriverWait(driver, 10).until(EC.presence_of_element_located(locator))
		
		def wait_for_focusable(*locators):
			wait_for(*locators)
			for locator in locators:
				WebDriverWait(driver, 10).until(EC.visibility_of_element_located(locator))
		
		def wait_for_clickable(*locators):
			wait_for(*locators)
			for locator in locators:
				WebDriverWait(driver, 10).until(EC.element_to_be_clickable(locator))
		
		def set_value(ele, *values):
			ele.clear()
			for value in values:
				ele.send_keys(value)

		try:
			# Login
			wait_for((By.ID, "signin-username"), (By.ID, "signin-password"))
			set_value(driver.find_element(By.ID, "signin-username"), username)
			set_value(driver.find_element(By.ID, "signin-password"), password, Keys.ENTER)

			# Initial PIN
			def enter_pin():
				wait_for_focusable((By.ID, "pin_value"))
				pin_field = driver.find_element(By.ID, "pin_value")
				pin_field.send_keys("2569")
				pin_field.send_keys(Keys.ENTER)
			enter_pin()
			
			for csv_row in tqdm(reader, "Robot: Items"):
				i = len(report)
				report.append([None, None])  # first two elements are for a potential error type and message
				
				try:
					upc = csv_row["UPC"].strip()
					if len(upc) == 0:
						continue  # skip if UPC field is empty
					quantity = csv_row["Shipped"]
					unit_cost = csv_row["Unit Price"]
					report[i].extend([upc, quantity, unit_cost])

					# search for this item by UPC
					driver.get("https://petmac.etailpet.com/retailer/catalog/list/")

					# refresh table
					wait_for_clickable((By.CSS_SELECTOR, ".fill-btn-light.mb-sm-0.mr-3"))
					driver.find_element(By.CSS_SELECTOR, ".fill-btn-light.mb-sm-0.mr-3").click()
					time.sleep(2)

					wait_for_focusable((By.CSS_SELECTOR, ".single-search-area input"))
					set_value(driver.find_element(By.CSS_SELECTOR, ".single-search-area input"), upc, Keys.ENTER)
					
					wait_for((By.ID, "advanced-search-table"))
					WebDriverWait(driver, 10).until(lambda _: len(driver.find_elements(By.CSS_SELECTOR, "#advanced-search-table tbody tr")) <= 1)
					trows = driver.find_elements(By.CSS_SELECTOR, "#advanced-search-table tbody tr")
					if not _check(len(trows) == 1, f"Log: UPC {upc} not found"):
						continue  # UPC not found. skip
					upc = trows[0].find_elements(By.TAG_NAME, "td")[1].text.strip()  # resolve "Case UPC" to (item) "UPC"
					report[i].append(upc)

					# Go to page for this item
					item_id = upc_map[upc]
					report[i].append(item_id)
					driver.get(f"https://petmac.etailpet.com/retailer/store-products/{item_id}/view/inventory/")

					# Get inital inventory for this item
					def get_quantity():
						wait_for((By.ID, "product_inventory_table"))
						return int(driver.find_element(By.CSS_SELECTOR, "#product_inventory_table tbody tr").find_elements(By.TAG_NAME, "td")[3].text)
					init_quantity = get_quantity()
					report[i].append(init_quantity)

					# Enter info
					wait_for((By.ID, "id_add_store"), (By.ID, "id_quantity"), (By.ID, "id_unitCost"), (By.ID, "id_vendor"), (By.ID, "add_inventory"))
					Select(driver.find_element(By.ID, "id_add_store")).select_by_value("1")
					set_value(driver.find_element(By.ID, "id_quantity"), quantity)
					set_value(driver.find_element(By.ID, "id_unitCost"), unit_cost)
					if vendor is not None:
						Select(driver.find_element(By.ID, "id_vendor")).select_by_value(vendor)
					driver.find_element(By.ID, "add_inventory").click()

					enter_pin() # PIN again

					# Verify Quantity updated
					time.sleep(1)
					WebDriverWait(driver, 10).until(lambda _: get_quantity() != init_quantity)
					actual_quantity = get_quantity()
					expected_quantity = init_quantity + int(quantity)
					_assert(actual_quantity == expected_quantity, f"Quantity didn't update as expected: Actual {actual_quantity}, Expected {expected_quantity}")
					report[i].append(actual_quantity)
				
				except:
					# exception processing this item. Log and recover.
					report[i][0], report[i][1], _ = sys.exc_info()
			
			# Let user know we are done
			s = str(out_path).replace('\\', '\\\\').replace('"', '\\"')
			driver.execute_script(f'alert("Done. See {s}");')
		
		except:
			# unhandled exception
			ex_type, ex, _ = sys.exc_info()
			ex_type = str(ex_type).replace('\n', ' ').replace('\\', '\\\\').replace('"', '\\"')
			ex = str(ex).replace('\n', ' ').replace('\\', '\\\\').replace('"', '\\"')
			driver.execute_script(f'alert("Robot error! {ex_type}: {ex}");')
			raise ex

		finally:
			with open(str(out_path), "w", encoding="utf-8", newline="") as f:
				writer = csv.writer(f)
				writer.writerow(["[Error Type]", "[Error Message], Invoice UPC, Quantity, Unit Cost, Item UPC, [Item ID], Prev. Quantity, New Quantity"])
				writer.writerows(report)


def main():
	try:
		in_path = Path(sys.argv[1])
		if   in_path.stem.find("--[EXTRACTED, PFX]--") >= 0:       vendor = pfx
		elif in_path.stem.find("--[EXTRACTED, Zeiglers]--") >= 0:  vendor = zeiglers
		elif in_path.stem.find("--[EXTRACTED, Phillips]--") >= 0:  vendor = phillips
		elif in_path.stem.find("--[EXTRACTED, GenPet]--") >= 0:    vendor = genpet
		elif in_path.stem.find("--[EXTRACTED, NAN]--") >= 0:       vendor = nan
		else:                                                      vendor = None
		execute(in_path, vendor=vendor)

	except:
		# top-level unhandled exception
		ex_type, ex, _ = sys.exc_info()
		root = Tk()
		root.withdraw()
		messagebox.showerror(str(ex_type), str(ex))

if __name__ == "__main__":
	main()
