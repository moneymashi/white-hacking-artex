package server

import "testing"

func TestConfiguredAdminUsername(t *testing.T) {
	for _, tc := range []struct{ value, want string }{{"", "ARTEX"}, {"  ", "ARTEX"}, {"kblife", "kblife"}, {" kblife ", "kblife"}} {
		t.Run(tc.value, func(t *testing.T) {
			t.Setenv("ARTEX_ADMIN_USERNAME", tc.value)
			if got := configuredAdminUsername(); got != tc.want {
				t.Fatalf("got %q, want %q", got, tc.want)
			}
		})
	}
}
