package app

import "errors"

// Add returns a + b; an overflow is reported, never returned as a sum.
func Add(a, b int) (int, error) {
	sum := a + b
	if (b > 0 && sum < a) || (b < 0 && sum > a) {
		return 0, errors.New("integer overflow")
	}
	return sum, nil
}
