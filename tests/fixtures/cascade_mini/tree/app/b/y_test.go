package b

import "testing"

func TestHalve(t *testing.T) {
	if Halve(5) != 2 {
		t.Fatal("Halve(5) != 2")
	}
}
