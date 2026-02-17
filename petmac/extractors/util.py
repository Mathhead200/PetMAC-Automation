import __future__
from copy import copy
from math import sqrt
from typing import TYPE_CHECKING
if TYPE_CHECKING:
	import pdfplumber


class Rect:
	__slots__ = ("x0", "x1", "y0", "y1")

	def __init__(self, word):
		self.x0 = word["x0"]
		self.x1 = word["x1"]
		self.y0 = word["top"]
		self.y1 = word["bottom"]
	
	def __iadd__(self, other: Rect) -> Rect:
		self.x0 = min(self.x0, other.x0)
		self.x1 = max(self.x1, other.x1)
		self.y0 = min(self.y0, other.y0)
		self.y1 = max(self.y1, other.y1)
		return self
	
	def __add__(self, other: Rect) -> Rect:
		result = copy(self)
		result += other
		return result

	@property
	def x(self):
		return (self.x0 + self.x1) / 2
	
	@property
	def y(self):
		return (self.y0 + self.y1) / 2


class Extract:
	__slots__ = ("text", "page_num", "rect")
	text: str
	page_num: int
	rect: Rect

	def __init__(self, text: str, page_num: int, rect: Rect):
		self.text = [text]
		self.page_num = page_num
		self.rect = rect

	def cmp(self, other) -> int|float:
		# order by page and (vertical) text position
		cmp = self.page_num - other.page_num
		if cmp != 0:
			return cmp
		return self.rect.y0 - other.rect.y0
	
	def __lt__(self, other) -> bool:  return self.cmp(other) < 0
	def __le__(self, other) -> bool:  return self.cmp(other) <= 0
	def __gt__(self, other) -> bool:  return self.cmp(other) > 0
	def __ge__(self, other) -> bool:  return self.cmp(other) >= 0
	def __eq__(self, other) -> bool:  return self.cmp(other) == 0
	def __ne__(self, other) -> bool:  return self.cmp(other) != 0
	
	def __str__(self) -> str:
		return " ".join(self.text)
	
	def __iadd__(self, other: Extract) -> Extract:
		# if self.page_num != other.page_num:
		#	raise ValueError(f"Can't add two Extract object on different pages: {self.page_num}, {other.page_num}")
		self.page_num = min(self.page_num, other.page_num)
		self.text += other.text
		self.rect += other.rect
		return self


def distSq(a: Rect, b: Rect) -> float:
	return (a.x - b.x)**2 + (a.y - b.y)**2

def dist(a: Rect, b: Rect) -> float:
	return sqrt(distSq(a, b))
