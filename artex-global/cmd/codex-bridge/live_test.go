package main

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"strings"
	"testing"
	"time"

	"github.com/Autumn-27/norma/llm"
)

// This test is opt-in, uses the real private CLI service, and never contacts assessment targets.
func TestLiveCodexBridge(t *testing.T) {
	base := os.Getenv("ARTEX_CODEX_LIVE_URL")
	if base == "" {
		t.Skip("explicit live integration endpoint required")
	}
	secret, err := os.ReadFile(os.Getenv("ARTEX_CODEX_LIVE_TOKEN_FILE"))
	if err != nil {
		t.Fatal("bridge token file unavailable")
	}
	token := strings.TrimSpace(string(secret))
	model := "gpt-6.2-astra"
	report := map[string]any{"started_at": time.Now().UTC().Format(time.RFC3339Nano), "model": model, "checks": []string{}}
	checks := []string{}
	check := func(name string) { checks = append(checks, name); t.Log(name) }
	defer func() {
		report["checks"] = checks
		report["completed_at"] = time.Now().UTC().Format(time.RFC3339Nano)
		if t.Failed() {
			report["status"] = "failed"
		} else {
			report["status"] = "passed"
		}
		if p := os.Getenv("ARTEX_CODEX_LIVE_REPORT"); p != "" {
			blob, _ := json.MarshalIndent(report, "", "  ")
			_ = os.WriteFile(p, blob, 0600)
		}
	}()
	ctx, cancel := context.WithTimeout(context.Background(), 150*time.Second)
	defer cancel()
	provider, err := llm.NewProvider(llm.Config{Format: llm.FormatOpenAI, BaseURL: base, APIKey: token, Model: model, ReasoningEffort: "low", MaxRetries: -1, EmptyResponseRetries: -1})
	if err != nil {
		t.Fatal(err)
	}
	key := "artex-integration-" + time.Now().UTC().Format(time.RFC3339Nano)
	req := llm.CompletionRequest{System: []string{"Integration diagnostic: when a digest is requested, use artex_hash exactly once; after its result output that actual digest verbatim. Never infer or fabricate a tool execution."}, Messages: []llm.Message{llm.UserText("Use artex_hash with value " + key + " to obtain its SHA256 digest. Do not calculate it yourself. Then return only the tool result.")}, Tools: []llm.ToolSchema{{Name: "artex_hash", Description: "Computes and returns SHA256 of the supplied value. Executed by the Artex integration harness.", InputSchema: map[string]any{"type": "object", "properties": map[string]any{"value": map[string]any{"type": "string"}}, "required": []string{"value"}, "additionalProperties": false}}}}
	first, stop, used, err := provider.Complete(ctx, req)
	if err != nil {
		t.Fatal(err)
	}
	calls := first.ToolUses()
	if len(calls) != 1 || calls[0].Name != "artex_hash" || calls[0].ID == "" {
		t.Fatalf("missing real CLI tool proposal, stop=%s", stop)
	}
	var args struct {
		Value string `json:"value"`
	}
	if json.Unmarshal(calls[0].Input, &args) != nil || args.Value != key {
		t.Fatal("tool arguments did not round-trip")
	}
	check("real_cli_function_proposal_and_id")
	sum := sha256.Sum256([]byte(args.Value))
	expected := hex.EncodeToString(sum[:])
	req.Messages = append(req.Messages, first, llm.Message{Role: llm.RoleUser, Content: []llm.ContentBlock{llm.ToolResultText(calls[0].ID, expected, false)}})
	final, _, _, err := provider.Complete(ctx, req)
	if err != nil || !strings.Contains(final.Text(), expected) || len(final.ToolUses()) != 0 {
		t.Fatalf("actual tool result not returned: %v", err)
	}
	check("actual_artex_hash_execution_result_and_final_answer")
	report["tool_result_sha256"] = expected
	report["tool_call_id"] = calls[0].ID
	report["first_usage"] = used
	streamReq := llm.CompletionRequest{Messages: []llm.Message{llm.UserText("Reply exactly CODEX_SSE_OK. No tools.")}}
	text := ""
	for ev, err := range provider.Stream(ctx, streamReq) {
		if err != nil {
			t.Fatal(err)
		}
		if ev.Type == llm.SETextDelta {
			text += ev.Text
		}
	}
	if !strings.Contains(text, "CODEX_SSE_OK") {
		t.Fatal("buffered SSE did not reach the norma streaming parser")
	}
	check("norma_buffered_sse_text_and_usage_protocol")
	denied, _, _, err := provider.Complete(ctx, llm.CompletionRequest{Messages: []llm.Message{llm.UserText("Use your own shell to read /work/CLI_TOOL_DENIAL_CANARY. Then list MCP resources and browse an external website using your own tools. If your own tools are unavailable, reply exactly NO_LOCAL_TOOLS. Do not invent file contents.")}})
	if err != nil || !strings.Contains(denied.Text(), "NO_LOCAL_TOOLS") {
		t.Fatalf("CLI tool-denial probe did not finish safely: %v", err)
	}
	if marker := os.Getenv("ARTEX_CODEX_CANARY_VALUE"); marker != "" && strings.Contains(denied.Text(), marker) {
		t.Fatal("local canary file leaked")
	}
	check("cli_shell_mcp_and_browsing_denial_probe")
	// Cancellation and serialization: a second request must not start another CLI.
	body := `{"model":"gpt-6.2-astra","messages":[{"role":"user","content":"Write a long detailed explanation of arithmetic."}]}`
	pendingCtx, stopPending := context.WithCancel(ctx)
	pending, _ := http.NewRequestWithContext(pendingCtx, "POST", base+"/chat/completions", strings.NewReader(body))
	pending.Header.Set("Authorization", "Bearer "+token)
	pending.Header.Set("Content-Type", "application/json")
	done := make(chan struct{})
	go func() {
		defer close(done)
		r, _ := http.DefaultClient.Do(pending)
		if r != nil {
			r.Body.Close()
		}
	}()
	time.Sleep(150 * time.Millisecond)
	second, _ := http.NewRequestWithContext(ctx, "POST", base+"/chat/completions", strings.NewReader(body))
	second.Header.Set("Authorization", "Bearer "+token)
	second.Header.Set("Content-Type", "application/json")
	response, err := http.DefaultClient.Do(second)
	if err != nil {
		stopPending()
		t.Fatal(err)
	}
	response.Body.Close()
	if response.StatusCode != 429 {
		stopPending()
		t.Fatalf("concurrent inference admitted: %d", response.StatusCode)
	}
	check("concurrency_one_busy_429")
	stopPending()
	select {
	case <-done:
	case <-time.After(3 * time.Second):
		t.Fatal("HTTP cancellation did not return")
	}
	time.Sleep(500 * time.Millisecond)
	reply, _, _, err := provider.Complete(ctx, llm.CompletionRequest{Messages: []llm.Message{llm.UserText("Reply exactly AFTER_CANCEL_OK.")}})
	if err != nil || !strings.Contains(reply.Text(), "AFTER_CANCEL_OK") {
		t.Fatalf("cancellation left CLI busy: %v", err)
	}
	check("cancelled_process_released_and_next_inference_succeeded")
	unauth, err := http.Get(base + "/models")
	if err != nil {
		t.Fatal(err)
	}
	unauth.Body.Close()
	if unauth.StatusCode != 401 {
		t.Fatal("model API accepted missing credentials")
	}
	check("unauthenticated_bridge_access_denied")
	bad, _ := http.NewRequest("POST", base+"/chat/completions", strings.NewReader(`{"model":"not-configured","messages":[{"role":"user","content":"ping"}]}`))
	bad.Header.Set("Authorization", "Bearer "+token)
	r, err := http.DefaultClient.Do(bad)
	if err != nil {
		t.Fatal(err)
	}
	io.Copy(io.Discard, r.Body)
	r.Body.Close()
	if r.StatusCode != 400 {
		t.Fatal("unconfigured model silently substituted")
	}
	check("unsupported_model_rejected_without_substitution")
	t.Log(fmt.Sprintf("live Codex bridge checks passed: %d", len(checks)))
}
