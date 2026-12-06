extends RefCounted
## Exact bounded decimal-to-binary64 conversion for already-validated JSON tokens.

const BASE := 1 << 26
const MASK := BASE - 1
const MAX_POWER5 := 5000

# Convert only JSON-validated tokens. Base-2^26 limbs keep integer products in int64.
static func parse(token: String) -> Dictionary:
	var negative := token.begins_with("-")
	var digits: Array[int] = []
	var fraction := 0
	var exponent := 0
	var exponent_negative := false
	var in_fraction := false
	var in_exponent := false
	var exponent_digits := 0
	for i in token.length():
		var code := token.unicode_at(i)
		if code == 45 and i == 0:
			continue
		if code == 46:
			in_fraction = true
			continue
		if code == 101 or code == 69:
			in_exponent = true
			in_fraction = false
			continue
		if in_exponent and (code == 43 or (code == 45 and exponent_digits == 0)):
			exponent_negative = code == 45
			continue
		if code < 48 or code > 57:
			return {"ok":false}
		if in_exponent:
			exponent_digits += 1
			if exponent < 100000:
				exponent = mini(100000, exponent * 10 + code - 48)
		else:
			digits.append(code - 48)
			if in_fraction:
				fraction += 1
	if exponent_negative:
		exponent = -exponent
	if not token.contains(".") and not token.to_lower().contains("e"):
		var integer := _int64_value(digits, negative)
		if integer.ok:
			return integer
	var first := 0
	while first < digits.size() and digits[first] == 0:
		first += 1
	if first == digits.size():
		return {"ok":true, "value":_signed_zero(negative)}
	var last := digits.size() - 1
	while last >= first and digits[last] == 0:
		last -= 1
	var significant: Array[int] = []
	for i in range(first, last + 1):
		significant.append(digits[i])
	var power10: int = exponent - fraction + (digits.size() - 1 - last)
	var decimal_order: int = significant.size() + power10 - 1
	if decimal_order > 309:
		return {"ok":true, "value":(-INF if negative else INF)}
	if decimal_order < -325:
		return {"ok":true, "value":_signed_zero(negative)}
	if abs(power10) > MAX_POWER5:
		return {"ok":false}
	var coefficient := _from_digits(significant)
	var numerator: Array = coefficient
	var denominator: Array = [1]
	if power10 >= 0:
		numerator = _pow5(power10, coefficient)
	else:
		denominator = _pow5(-power10, [1])
	var rounded := _round_exact(numerator, denominator, power10)
	if rounded.inf:
		return {"ok":true, "value":(-INF if negative else INF)}
	return {"ok":true, "value":_make_float(rounded, negative)}

static func _int64_value(digits: Array, negative: bool) -> Dictionary:
	var first := 0
	while first < digits.size() and digits[first] == 0:
		first += 1
	if first == digits.size():
		return {"ok":true, "value":0}
	var text := ""
	for i in range(first, digits.size()):
		text += str(digits[i])
	var limit := "9223372036854775808" if negative else "9223372036854775807"
	if text.length() > limit.length() or (text.length() == limit.length() and text > limit):
		return {"ok":false}
	var magnitude: int = 0
	for digit in range(first, digits.size()):
		magnitude = magnitude * 10 + digits[digit]
	if negative and text == "9223372036854775808":
		return {"ok":true, "value":-9223372036854775807 - 1}
	return {"ok":true, "value":(-magnitude if negative else magnitude)}

static func _signed_zero(negative: bool) -> float:
	var bytes := PackedByteArray()
	bytes.resize(8)
	bytes.encode_u32(0, 0)
	bytes.encode_u32(4, 0x80000000 if negative else 0)
	return bytes.decode_double(0)

static func _pow5(count: int, source: Array) -> Array:
	var result: Array = source.duplicate()
	for _i in count:
		result = _mul_small(result, 5)
	return result

static func _from_digits(digits: Array) -> Array:
	var result: Array = []
	for digit in digits:
		result = _mul_small(result, 10)
		if digit:
			result = _add_small(result, digit)
	return result

static func _from_int(value: int) -> Array:
	var result: Array = []
	var rest := value
	while rest > 0:
		result.append(rest & MASK)
		rest >>= 26
	return result

static func _add_small(source: Array, value: int) -> Array:
	var result: Array = source.duplicate()
	var carry := value
	var i := 0
	while carry > 0:
		if i == result.size():
			result.append(0)
		var current: int = result[i] + carry
		result[i] = current & MASK
		carry = current >> 26
		i += 1
	return result

static func _mul_small(source: Array, value: int) -> Array:
	if source.is_empty():
		return []
	var result: Array = source.duplicate()
	var carry := 0
	for i in result.size():
		var current: int = result[i] * value + carry
		result[i] = current & MASK
		carry = int(current / BASE)
	while carry:
		result.append(carry & MASK)
		carry >>= 26
	return result

static func _mul(left: Array, right: Array) -> Array:
	if left.is_empty() or right.is_empty():
		return []
	var result: Array = []
	result.resize(left.size() + right.size() + 1)
	for i in result.size():
		result[i] = 0
	for i in left.size():
		var carry := 0
		for j in right.size():
			var current: int = result[i + j] + left[i] * right[j] + carry
			result[i + j] = current & MASK
			carry = int(current / BASE)
		var position := i + right.size()
		while carry:
			var current: int = result[position] + carry
			result[position] = current & MASK
			carry = current >> 26
			position += 1
	return _trim(result)

static func _add(left: Array, right: Array) -> Array:
	var result: Array = []
	var carry := 0
	for i in maxi(left.size(), right.size()):
		var current := carry
		if i < left.size(): current += left[i]
		if i < right.size(): current += right[i]
		result.append(current & MASK)
		carry = current >> 26
	if carry: result.append(carry)
	return result

static func _shift(source: Array, bits: int) -> Array:
	if source.is_empty():
		return []
	if bits <= 0:
		return source.duplicate()
	var whole := int(bits / 26)
	var remainder := bits % 26
	var result: Array = []
	for _i in whole: result.append(0)
	var carry := 0
	for limb in source:
		var current: int = (limb << remainder) + carry
		result.append(current & MASK)
		carry = current >> 26
	if carry: result.append(carry)
	return result

static func _trim(source: Array) -> Array:
	var result: Array = source.duplicate()
	while not result.is_empty() and result[-1] == 0:
		result.pop_back()
	return result

static func _compare(left: Array, right: Array) -> int:
	var a := _trim(left)
	var b := _trim(right)
	if a.size() != b.size(): return 1 if a.size() > b.size() else -1
	for i in range(a.size() - 1, -1, -1):
		if a[i] != b[i]: return 1 if a[i] > b[i] else -1
	return 0

static func _fields(exponent: int, fraction: int) -> Dictionary:
	var mantissa: int = fraction if exponent == 0 else (1 << 52) + fraction
	return {"inf":false, "exponent":exponent, "fraction":fraction,
		"mantissa":mantissa, "power":(-1074 if exponent == 0 else exponent - 1023 - 52)}

static func _midpoint(left: Dictionary, right: Dictionary) -> Dictionary:
	var power: int = mini(left.power, right.power)
	var sum := _add(_shift(_from_int(left.mantissa), left.power - power),
		_shift(_from_int(right.mantissa), right.power - power))
	var midpoint_power := power - 1
	if midpoint_power >= 0:
		return {"mantissa":_shift(sum, midpoint_power), "denominator_power":0}
	return {"mantissa":sum, "denominator_power":-midpoint_power}

static func _overflow_midpoint() -> Dictionary:
	return {"mantissa":_from_int((1 << 54) - 1), "denominator_power":-970}

static func _compare_midpoint(numerator: Array, denominator: Array, power10: int, midpoint: Dictionary) -> int:
	var left: Array = numerator
	var right: Array = _mul(denominator, midpoint.mantissa)
	var shift: int = power10 + midpoint.denominator_power
	if shift >= 0:
		left = _shift(left, shift)
	else:
		right = _shift(right, -shift)
	return _compare(left, right)

static func _compare_value(numerator: Array, denominator: Array, power10: int, value: Dictionary) -> int:
	var left: Array = numerator
	var right: Array = _mul(denominator, _from_int(value.mantissa))
	var shift: int = power10 - value.power
	if shift >= 0:
		left = _shift(left, shift)
	else:
		right = _shift(right, -shift)
	return _compare(left, right)

static func _round_exact(numerator: Array, denominator: Array, power10: int) -> Dictionary:
	# Binary-search the ordered positive finite bit patterns, then compare the exact
	# decimal rational with the adjacent midpoint (ties go to the even significand).
	var low: int = 0
	var high: int = 0x7fefffffffffffff
	while low <= high:
		var middle: int = low + ((high - low) >> 1)
		var candidate := _fields((middle >> 52) & 0x7ff, middle & ((1 << 52) - 1))
		var comparison := _compare_value(numerator, denominator, power10, candidate)
		if comparison == 0:
			return candidate
		if comparison > 0:
			low = middle + 1
		else:
			high = middle - 1
	if low > 0x7fefffffffffffff:
		var overflow := _compare_midpoint(numerator, denominator, power10, _overflow_midpoint())
		if overflow >= 0:
			return {"inf":true}
		return _fields(2046, (1 << 52) - 1)
	var lower := _fields((high >> 52) & 0x7ff, high & ((1 << 52) - 1))
	var upper := _fields((low >> 52) & 0x7ff, low & ((1 << 52) - 1))
	var midpoint := _compare_midpoint(numerator, denominator, power10, _midpoint(lower, upper))
	if midpoint < 0:
		return lower
	if midpoint > 0:
		return upper
	return lower if (lower.mantissa & 1) == 0 else upper

static func _make_float(value: Dictionary, negative: bool) -> float:
	var fraction: int = value.fraction
	var high: int = (value.exponent << 20) | int(fraction / 4294967296)
	if negative: high |= 0x80000000
	var bytes := PackedByteArray()
	bytes.resize(8)
	bytes.encode_u32(0, fraction & 0xffffffff)
	bytes.encode_u32(4, high)
	return bytes.decode_double(0)
