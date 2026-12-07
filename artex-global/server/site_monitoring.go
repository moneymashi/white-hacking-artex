package server

import (
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"os"
	"path/filepath"
)

// siteMonitoring only reads the collector snapshot; browser requests never run checks.
func (s *Server) siteMonitoring(w http.ResponseWriter, r *http.Request) {
	path := os.Getenv("ARTEX_MONITORING_FILE")
	if path == "" {
		path = "/app/monitoring/sites.json"
	}
	w.Header().Set("Cache-Control", "no-store")
	f, err := os.Open(path)
	if errors.Is(err, os.ErrNotExist) {
		snapshot := map[string]any{"schema_version": 1, "generated_at": nil, "source": "", "sites": []any{}, "history": []any{}}
		attachCollector(snapshot, path)
		writeJSON(w, 200, snapshot)
		return
	}
	if err != nil {
		writeErr(w, 503, "모니터링 자료를 읽을 수 없습니다")
		return
	}
	defer f.Close()
	data, err := io.ReadAll(io.LimitReader(f, 2*1024*1024+1))
	if err != nil || len(data) > 2*1024*1024 || !json.Valid(data) {
		writeErr(w, 503, "모니터링 자료 형식이 올바르지 않습니다")
		return
	}
	var snapshot map[string]any
	if json.Unmarshal(data, &snapshot) != nil || snapshot == nil {
		writeErr(w, 503, "모니터링 자료 형식이 올바르지 않습니다")
		return
	}
	attachCollector(snapshot, path)
	writeJSON(w, 200, snapshot)
}

// Heartbeat comes from the separate collector container. A stale/missing heartbeat
// must never be presented as a working daily schedule.
func attachCollector(snapshot map[string]any, path string) {
	if status, err := os.ReadFile(filepath.Join(filepath.Dir(path), "collector.json")); err == nil && len(status) < 65536 {
		var collector map[string]any
		if json.Unmarshal(status, &collector) == nil && collector != nil {
			snapshot["collector"] = collector
		}
	}
}
