package server

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"path/filepath"
	"testing"
)

func TestAssessmentEvidenceIntegrityAndAuth(t *testing.T) {
	root := t.TempDir()
	t.Setenv("ARTEX_EVIDENCE_DIR", root)
	s := &Server{}
	date, run, host := "20261206", "20261206T010000-1234abcd", "www.kblife.co.kr"
	dir := filepath.Join(root, date, run)
	if err := os.MkdirAll(filepath.Join(dir, host), 0700); err != nil {
		t.Fatal(err)
	}
	write := func(name string, data []byte) {
		t.Helper()
		if err := os.WriteFile(filepath.Join(dir, name), data, 0600); err != nil {
			t.Fatal(err)
		}
	}
	png := []byte("test-byte-sequence")
	write(host+"/screenshot.png", png)
	sites := []map[string]string{}
	for h := range evidenceHosts {
		sites = append(sites, map[string]string{"host": h})
	}
	doc := map[string]any{"date": date, "run_id": run, "sites": sites, "artifacts": []evidenceArtifact{{Path: host + "/screenshot.png", Hash: evidenceHash(png), Bytes: int64(len(png))}}}
	seal := func() {
		t.Helper()
		raw, _ := json.Marshal(doc)
		write("manifest.json", raw)
		marker, _ := json.Marshal(map[string]string{"run_id": run, "manifest_sha256": evidenceHash(raw)})
		write("COMPLETE.json", marker)
		index, _ := json.Marshal(map[string]string{"date": date, "run_id": run, "manifest_sha256": evidenceHash(raw)})
		if err := os.WriteFile(filepath.Join(root, "latest.json"), index, 0600); err != nil {
			t.Fatal(err)
		}
	}
	seal()
	get := func(handler http.HandlerFunc, target string) *httptest.ResponseRecorder {
		w := httptest.NewRecorder()
		handler(w, httptest.NewRequest("GET", target, nil))
		return w
	}
	query := "/api/assessment-evidence/file?" + url.Values{"date": {date}, "run": {run}, "host": {host}, "name": {"screenshot.png"}}.Encode()
	if w := get(s.assessmentEvidence, "/"); w.Code != 200 {
		t.Fatalf("sealed run: %d %s", w.Code, w.Body.String())
	}
	if w := get(s.assessmentEvidenceFile, query); w.Code != 200 || w.Body.String() != string(png) || w.Header().Get("X-Content-Type-Options") != "nosniff" {
		t.Fatalf("artifact: %d", w.Code)
	}
	for _, handler := range []http.HandlerFunc{s.assessmentEvidence, s.assessmentEvidenceFile} {
		w := httptest.NewRecorder()
		s.requireAuth(handler).ServeHTTP(w, httptest.NewRequest("GET", query, nil))
		if w.Code != 401 {
			t.Fatalf("unauthenticated artifact: %d", w.Code)
		}
	}
	write(host+"/screenshot.png", []byte("tampered"))
	if w := get(s.assessmentEvidenceFile, query); w.Code != 503 {
		t.Fatalf("tamper accepted: %d", w.Code)
	}
	write(host+"/screenshot.png", png)
	for _, bad := range []string{"..", "www.kblife.co.kr/..", "other.example", "%2e%2e"} {
		u := "/api/assessment-evidence/file?" + url.Values{"date": {date}, "run": {run}, "host": {bad}, "name": {"screenshot.png"}}.Encode()
		if w := get(s.assessmentEvidenceFile, u); w.Code != 400 {
			t.Fatalf("invalid host accepted: %q %d", bad, w.Code)
		}
	}
	if _, err := safeEvidenceRead(root, date, run, "../../secret"); err == nil {
		t.Fatal("path traversal accepted")
	}
	outside := filepath.Join(t.TempDir(), "secret")
	if err := os.WriteFile(outside, png, 0600); err != nil {
		t.Fatal(err)
	}
	if err := os.Remove(filepath.Join(dir, host, "screenshot.png")); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink(outside, filepath.Join(dir, host, "screenshot.png")); err != nil {
		t.Fatal(err)
	}
	if w := get(s.assessmentEvidenceFile, query); w.Code != 404 {
		t.Fatalf("symlink escape: %d", w.Code)
	}
	doc["run_id"] = "20261206T010000-deadbeef"
	seal()
	if w := get(s.assessmentEvidence, "/"); w.Code != 503 {
		t.Fatalf("wrong identity accepted: %d", w.Code)
	}
	doc["run_id"] = run
	doc["sites"] = sites[:7]
	seal()
	if w := get(s.assessmentEvidence, "/"); w.Code != 503 {
		t.Fatalf("missing target accepted: %d", w.Code)
	}
}
