package server

import (
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestSiteMonitoringSnapshotAndAuth(t *testing.T) {
	path := filepath.Join(t.TempDir(), "sites.json")
	t.Setenv("ARTEX_MONITORING_FILE", path)
	s := &Server{}
	get := func() *httptest.ResponseRecorder {
		w := httptest.NewRecorder()
		s.siteMonitoring(w, httptest.NewRequest("GET", "/api/site-monitoring", nil))
		return w
	}
	if w := get(); w.Code != 200 || !strings.Contains(w.Body.String(), `"generated_at":null`) {
		t.Fatalf("missing snapshot: %d %s", w.Code, w.Body.String())
	}
	if err := os.WriteFile(path, []byte(`{"schema_version":1,"sites":[],"history":[]}`), 0600); err != nil {
		t.Fatal(err)
	}
	if w := get(); w.Code != 200 || w.Header().Get("Cache-Control") != "no-store" {
		t.Fatalf("snapshot: %d", w.Code)
	}
	if err := os.WriteFile(filepath.Join(filepath.Dir(path), "collector.json"), []byte(`{"enabled":true,"heartbeat_at":"2026-12-05T07:00:00+09:00"}`), 0600); err != nil {
		t.Fatal(err)
	}
	if w := get(); !strings.Contains(w.Body.String(), `"collector":{"enabled":true`) {
		t.Fatalf("collector heartbeat missing: %s", w.Body.String())
	}
	if err := os.WriteFile(path, []byte(`{broken`), 0600); err != nil {
		t.Fatal(err)
	}
	if w := get(); w.Code != 503 {
		t.Fatalf("malformed snapshot: %d", w.Code)
	}
	w := httptest.NewRecorder()
	s.requireAuth(http.HandlerFunc(s.siteMonitoring)).ServeHTTP(w, httptest.NewRequest("GET", "/api/site-monitoring", nil))
	if w.Code != 401 {
		t.Fatalf("unauthenticated access: %d", w.Code)
	}
}
