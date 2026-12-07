package server

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"regexp"
	"strings"
)

var evidenceDate = regexp.MustCompile(`^[0-9]{8}$`)
var evidenceRun = regexp.MustCompile(`^[0-9]{8}T[0-9]{6}-[a-f0-9]{8}$`)
var evidenceHosts = map[string]bool{"www.kblife.co.kr": true, "m.kblife.co.kr": true, "omobile.kblife.co.kr": true, "id.kblife.co.kr": true, "sfa.kblife.co.kr": true, "www.kbgoldenlife.co.kr": true, "m.kbgoldenlife.co.kr": true, "sfa-ftr.kblife.co.kr": true}

type evidenceArtifact struct {
	Path  string `json:"path"`
	Hash  string `json:"sha256"`
	Bytes int64  `json:"bytes"`
}
type evidenceManifest struct {
	Run   string `json:"run_id"`
	Date  string `json:"date"`
	Sites []struct {
		Host string `json:"host"`
	} `json:"sites"`
	Artifacts []evidenceArtifact `json:"artifacts"`
}

func evidenceRoot() string {
	if root := os.Getenv("ARTEX_EVIDENCE_DIR"); root != "" {
		return root
	}
	return "/app/evidence"
}
func evidenceHash(data []byte) string { v := sha256.Sum256(data); return hex.EncodeToString(v[:]) }
func safeEvidenceRead(root, date, run, name string) ([]byte, error) {
	if !evidenceDate.MatchString(date) || !evidenceRun.MatchString(run) || !strings.HasPrefix(run, date+"T") {
		return nil, fmt.Errorf("invalid_evidence_id")
	}
	if filepath.IsAbs(name) || strings.Contains(name, "\\") {
		return nil, fmt.Errorf("invalid_evidence_path")
	}
	for _, p := range strings.Split(name, "/") {
		if p == ".." || p == "." || p == "" {
			return nil, fmt.Errorf("invalid_evidence_path")
		}
	}
	base, err := filepath.Abs(root)
	if err != nil {
		return nil, err
	}
	real, err := filepath.EvalSymlinks(filepath.Join(base, date, run, name))
	if err != nil {
		return nil, err
	}
	// Resolve the root, but reject links escaping the requested run.
	base, err = filepath.EvalSymlinks(base)
	if err != nil {
		return nil, err
	}
	runBase := filepath.Join(base, date, run)
	rel, err := filepath.Rel(runBase, real)
	if err != nil || rel == ".." || strings.HasPrefix(rel, "../") {
		return nil, fmt.Errorf("evidence_path_escape")
	}
	info, err := os.Stat(real)
	if err != nil || !info.Mode().IsRegular() || info.Size() > 8*1024*1024 {
		return nil, fmt.Errorf("evidence_file_unavailable")
	}
	return os.ReadFile(real)
}
func sealedEvidence(root, date, run string) ([]byte, evidenceManifest, error) {
	var manifest evidenceManifest
	raw, err := safeEvidenceRead(root, date, run, "manifest.json")
	if err != nil {
		return nil, manifest, err
	}
	seal, err := safeEvidenceRead(root, date, run, "COMPLETE.json")
	var marker struct {
		Run  string `json:"run_id"`
		Hash string `json:"manifest_sha256"`
	}
	if err != nil || json.Unmarshal(seal, &marker) != nil || marker.Run != run || evidenceHash(raw) != marker.Hash || json.Unmarshal(raw, &manifest) != nil || manifest.Run != run || manifest.Date != date || len(manifest.Sites) != 8 {
		return nil, manifest, fmt.Errorf("evidence_seal_invalid")
	}
	seen := map[string]bool{}
	for _, s := range manifest.Sites {
		if !evidenceHosts[s.Host] || seen[s.Host] {
			return nil, manifest, fmt.Errorf("evidence_scope_invalid")
		}
		seen[s.Host] = true
	}
	return raw, manifest, nil
}
func (s *Server) assessmentEvidence(w http.ResponseWriter, r *http.Request) {
	root := evidenceRoot()
	w.Header().Set("Cache-Control", "no-store")
	raw, err := os.ReadFile(filepath.Join(root, "latest.json"))
	if os.IsNotExist(err) {
		writeJSON(w, 200, map[string]any{"status": "no_evidence", "sites": []any{}})
		return
	}
	var latest struct {
		Date string `json:"date"`
		Run  string `json:"run_id"`
		Hash string `json:"manifest_sha256"`
	}
	if err != nil || json.Unmarshal(raw, &latest) != nil {
		writeErr(w, 503, "증적 인덱스를 읽을 수 없습니다")
		return
	}
	date, run := r.URL.Query().Get("date"), r.URL.Query().Get("run")
	if date == "" && run == "" {
		date, run = latest.Date, latest.Run
	}
	data, _, err := sealedEvidence(root, date, run)
	if err != nil {
		writeErr(w, 503, "증적 실행·무결성 검증 실패")
		return
	}
	if run == latest.Run && (date != latest.Date || evidenceHash(data) != latest.Hash) {
		writeErr(w, 503, "증적 인덱스 정합성 검증 실패")
		return
	}
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.Header().Set("X-Content-Type-Options", "nosniff")
	_, _ = w.Write(data)
}
func (s *Server) assessmentEvidenceFile(w http.ResponseWriter, r *http.Request) {
	date, run, host, name := r.URL.Query().Get("date"), r.URL.Query().Get("run"), r.URL.Query().Get("host"), r.URL.Query().Get("name")
	allowed := map[string]string{"screenshot.png": "image/png", "errors.jsonl": "application/x-ndjson", "network.json": "application/json", "browser.json": "application/json", "manifest.json": "application/json"}
	mime, ok := allowed[name]
	if !ok || host != "" && !evidenceHosts[host] {
		writeErr(w, 400, "증적 파일 식별자가 올바르지 않습니다")
		return
	}
	root := evidenceRoot()
	raw, manifest, err := sealedEvidence(root, date, run)
	if err != nil {
		writeErr(w, 503, "증적 실행·무결성 검증 실패")
		return
	}
	artifact := name
	if name != "manifest.json" {
		if host == "" {
			writeErr(w, 400, "도메인이 필요합니다")
			return
		}
		artifact = filepath.Join(host, name)
	}
	data := raw
	valid := name == "manifest.json"
	if !valid {
		data, err = safeEvidenceRead(root, date, run, artifact)
		if err != nil {
			writeErr(w, 404, "증적 파일을 찾을 수 없습니다")
			return
		}
		for _, a := range manifest.Artifacts {
			if a.Path == artifact && a.Hash == evidenceHash(data) && a.Bytes == int64(len(data)) {
				valid = true
				break
			}
		}
	}
	if !valid {
		writeErr(w, 503, "증적 파일 해시 검증 실패")
		return
	}
	w.Header().Set("Content-Type", mime)
	w.Header().Set("X-Content-Type-Options", "nosniff")
	w.Header().Set("Cache-Control", "no-store")
	_, _ = w.Write(data)
}
