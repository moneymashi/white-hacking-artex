package main

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func testBridge() *bridge {
	b := &bridge{token: strings.Repeat("s", 40), model: "configured-model", slot: make(chan struct{}, 1), timeout: time.Second}
	b.run = func(context.Context, request) (result, error) {
		return result{Answer: answer{Content: "OK", Calls: []proposal{}}, Usage: &usage{Input: 12, Output: 2}}, nil
	}
	return b
}
func call(b *bridge, body string, auth bool) *httptest.ResponseRecorder {
	r := httptest.NewRequest("POST", "/v1/chat/completions", strings.NewReader(body))
	if auth {
		r.Header.Set("Authorization", "Bearer "+b.token)
	}
	w := httptest.NewRecorder()
	b.handler().ServeHTTP(w, r)
	return w
}

const basic = `{"model":"configured-model","messages":[{"role":"user","content":"ping"}]}`

func TestAuthModelAndProtocol(t *testing.T) {
	b := testBridge()
	if w := call(b, basic, false); w.Code != 401 {
		t.Fatalf("unauthenticated: %d", w.Code)
	}
	if w := call(b, strings.ReplaceAll(basic, "configured-model", "other-model"), true); w.Code != 400 {
		t.Fatalf("model substitution accepted: %d", w.Code)
	}
	if w := call(b, basic+" {}", true); w.Code != 400 {
		t.Fatalf("trailing data accepted: %d", w.Code)
	}
	if w := call(b, `{"model":"configured-model","messages":[{"role":"user","content":[{"type":"image_url"}]}]}`, true); w.Code != 400 {
		t.Fatalf("unsupported image accepted: %d", w.Code)
	}
	w := call(b, basic, true)
	if w.Code != 200 || !strings.Contains(w.Body.String(), `"content":"OK"`) || !strings.Contains(w.Body.String(), `"prompt_tokens":12`) {
		t.Fatalf("real protocol conversion: %d %s", w.Code, w.Body.String())
	}
	w = call(b, strings.TrimSuffix(basic, "}")+`,"stream":true}`, true)
	if w.Code != 200 || w.Header().Get("Content-Type") != "text/event-stream" || !strings.Contains(w.Body.String(), "data: [DONE]") {
		t.Fatalf("SSE conversion failed: %d", w.Code)
	}
}
func TestToolSchemaAndSelection(t *testing.T) {
	req := request{Tools: []tool{{Type: "function", Function: function{Name: "lookup", Parameters: map[string]any{"type": "object", "properties": map[string]any{"id": map[string]any{"type": "integer"}}, "required": []string{"id"}, "additionalProperties": false}}}}}
	if err := validate(req, answer{Calls: []proposal{{Name: "lookup", Arguments: `{"id":7}`}}}); err != nil {
		t.Fatal(err)
	}
	for _, p := range []proposal{{Name: "shell", Arguments: `{}`}, {Name: "lookup", Arguments: `{"id":"wrong"}`}, {Name: "lookup", Arguments: `{"id":7,"extra":1}`}, {Name: "lookup", Arguments: `[]`}} {
		if err := validate(req, answer{Calls: []proposal{p}}); err == nil {
			t.Fatalf("invalid proposal accepted: %+v", p)
		}
	}
	req.ToolChoice = json.RawMessage(`"none"`)
	if validate(req, answer{Calls: []proposal{{Name: "lookup", Arguments: `{"id":7}`}}}) == nil {
		t.Fatal("tool_choice ignored")
	}
	req.Tools[0].Function.Parameters = map[string]any{"$ref": "file:///etc/passwd"}
	if _, err := toolSchemas(req); err == nil {
		t.Fatal("external schema reference accepted")
	}
}
func TestCancellationBusyAndNextRequest(t *testing.T) {
	b := testBridge()
	started := make(chan struct{})
	b.run = func(ctx context.Context, _ request) (result, error) {
		close(started)
		<-ctx.Done()
		return result{}, ctx.Err()
	}
	ctx, cancel := context.WithCancel(context.Background())
	r := httptest.NewRequest("POST", "/v1/chat/completions", strings.NewReader(basic)).WithContext(ctx)
	r.Header.Set("Authorization", "Bearer "+b.token)
	done := make(chan struct{})
	go func() { b.handler().ServeHTTP(httptest.NewRecorder(), r); close(done) }()
	<-started
	if w := call(b, basic, true); w.Code != http.StatusTooManyRequests {
		t.Fatalf("concurrency limit: %d", w.Code)
	}
	cancel()
	select {
	case <-done:
	case <-time.After(time.Second):
		t.Fatal("cancel did not release request")
	}
	b.run = testBridge().run
	if w := call(b, basic, true); w.Code != 200 {
		t.Fatalf("cancel leaked slot: %d", w.Code)
	}
}
func TestSubprocessCancellationAndNoInheritedSecrets(t *testing.T) {
	dir := t.TempDir()
	script := filepath.Join(dir, "cli")
	if err := os.WriteFile(script, []byte("#!/bin/sh\ncat >/dev/null\nsleep 30 &\nwait\n"), 0700); err != nil {
		t.Fatal(err)
	}
	b := testBridge()
	b.binary = script
	b.work = dir
	b.home = dir
	t.Setenv("ARTEX_PRIVATE_TEST_SECRET", "must-not-be-in-child")
	cmd := b.command(request{Model: b.model}, dir)
	for _, v := range cmd.Env {
		if strings.Contains(v, "ARTEX_PRIVATE_TEST_SECRET") {
			t.Fatal("inherited secret environment")
		}
	}
	ctx, cancel := context.WithTimeout(context.Background(), 100*time.Millisecond)
	defer cancel()
	start := time.Now()
	_, err := b.execute(ctx, request{Model: b.model, Messages: []map[string]any{{"role": "user", "content": "ping"}}})
	if err == nil || !strings.Contains(err.Error(), "cancelled") || time.Since(start) > 2*time.Second {
		t.Fatalf("subprocess cancellation: %v", err)
	}
}

func TestWarningAndForbiddenCLIActivity(t *testing.T) {
	dir := t.TempDir()
	script := filepath.Join(dir, "cli")
	b := testBridge()
	b.binary = script
	b.work = dir
	b.home = dir
	write := func(lines string) {
		t.Helper()
		if err := os.WriteFile(script, []byte("#!/bin/sh\ncat >/dev/null\ncat <<'EVENTS'\n"+lines+"\nEVENTS\n"), 0700); err != nil {
			t.Fatal(err)
		}
	}
	write(`{"type":"item.completed","item":{"type":"error","message":"Code Mode is unavailable because code-mode host is disabled. Code mode will fail closed."}}
{"type":"item.completed","item":{"type":"agent_message","text":"{\"content\":\"OK\",\"tool_calls\":[]}"}}
{"type":"turn.completed","usage":{"input_tokens":10,"output_tokens":2}}`)
	req := request{Model: b.model, Messages: []map[string]any{{"role": "user", "content": "ping"}}}
	res, err := b.execute(context.Background(), req)
	if err != nil || res.Answer.Content != "OK" {
		t.Fatalf("expected disabled feature diagnostic: %v", err)
	}
	write(`{"type":"item.started","item":{"type":"command_execution"}}`)
	if _, err = b.execute(context.Background(), req); err == nil || err.Error() != "unexpected_cli_tool_activity" {
		t.Fatalf("CLI action accepted: %v", err)
	}
}
