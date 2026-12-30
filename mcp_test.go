package main

import (
	"strings"
	"testing"
)

func TestMCPDoesNotLeakAPIKeys(t *testing.T) {
	t.Setenv("OPENAI_API_KEY", "sk-secret-test")
	t.Setenv("ANTHROPIC_API_KEY", "sk-ant-secret-test")
	t.Setenv("GEMINI_API_KEY", "gem-secret-test")

	script := `
import json, os, sys
for line in sys.stdin:
    msg = json.loads(line)
    if msg.get("method") == "initialize":
        print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": {}}), flush=True)
    elif msg.get("method") == "tools/call":
        leaked = [k for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY") if k in os.environ]
        print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": {"leaked": leaked}}), flush=True)
        break
`
	tool := Tool{Comando: []string{"python3", "-c", script}, Herramienta: "check"}
	out, err := tool.call()
	if err != nil {
		t.Fatalf("mcp call failed: %v", err)
	}
	if !strings.Contains(out, `"leaked":[]`) && !strings.Contains(out, `"leaked": []`) {
		t.Fatalf("MCP inherited API keys: %s", out)
	}
}
