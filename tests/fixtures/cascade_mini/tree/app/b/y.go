package b

// Halve is the whole of the nested package. In path order app/b/** stands
// between app/a.go and app/z.go, so the directory app is not contiguous: a
// zone grouped over adjacent lines would split it in two.
func Halve(n int) int {
	return n / 2
}
