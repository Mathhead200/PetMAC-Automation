
def _assert(predicate, message, ex_type=ValueError) -> None:
	if not predicate:
		raise ex_type(message)

def _check(predicate, message, f=print) -> bool:
	if not predicate:
		f(message)
	return predicate

def _compound(op, *xs):
	""" op is a transitive booelan operator, e.g. __eq__, __lt__, __le__ """
	for i in range(len(xs) - 1):
		if not op(xs[i], xs[i + 1]):
			return False
	return True

def eq(*xs):
	""" (Compound) Equals """
	return _compound(lambda a, b: a == b, *xs)

def lt(*xs):
	""" (Compound, Strictly) Less than """
	return _compound(lambda a, b: a < b, *xs)

def le(*xs):
	""" (Compound) Less than or equal to """
	return _compound(lambda a, b: a <= b, *xs)

def gt(*xs):
	""" (Compound, Strictly) Greater then """
	return _compound(lambda a, b: a > b, *xs)

def ge(*xs):
	""" (Compound) Greater then or equal to """
	return _compound(lambda a, b: a >= b, *xs)
