package app

import "testing"

func TestAdd(t *testing.T) {
	got, err := Add(2, 3)
	if err != nil || got != 5 {
		t.Fatalf("Add(2, 3) = %d, %v; want 5, nil", got, err)
	}
}

func TestAddOverflow(t *testing.T) {
	if _, err := Add(1<<62, 1<<62); err == nil {
		t.Fatal("Add(1<<62, 1<<62) accepted an overflow")
	}
}
