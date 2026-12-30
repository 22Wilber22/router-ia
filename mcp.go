package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os/exec"
	"time"
)

type Tool struct {
	Comando     []string
	Herramienta string
	Argumentos  map[string]any
}

func (t Tool) call() (string, error) {
	if len(t.Comando) == 0 || t.Herramienta == "" {
		return "", fmt.Errorf("consulta MCP desconocida")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, t.Comando[0], t.Comando[1:]...)
	cmd.Env = safeEnv()
	in, e := cmd.StdinPipe()
	if e != nil {
		return "", e
	}
	out, e := cmd.StdoutPipe()
	if e != nil {
		return "", e
	}
	if e = cmd.Start(); e != nil {
		return "", e
	}
	defer func() { in.Close(); cancel(); cmd.Wait() }()
	enc, dec := json.NewEncoder(in), json.NewDecoder(out)
	rpc := func(id int, method string, params any) (string, error) {
		msg := map[string]any{"jsonrpc": "2.0", "method": method, "params": params}
		if id != 0 {
			msg["id"] = id
		}
		if e := enc.Encode(msg); e != nil || id == 0 {
			return "", e
		}
		for {
			var r struct {
				ID            int
				Result, Error json.RawMessage
			}
			if e := dec.Decode(&r); e != nil {
				return "", e
			}
			if r.ID != id {
				continue
			}
			if r.Error != nil {
				return "", fmt.Errorf("MCP %q", r.Error)
			}
			return string(r.Result), nil
		}
	}
	_, e = rpc(1, "initialize", map[string]any{"protocolVersion": "2025-06-18", "capabilities": struct{}{}, "clientInfo": map[string]string{"name": "router", "version": "1"}})
	if e != nil {
		return "", e
	}
	if _, e = rpc(0, "notifications/initialized", struct{}{}); e != nil {
		return "", e
	}
	if t.Argumentos == nil {
		t.Argumentos = map[string]any{}
	}
	return rpc(2, "tools/call", map[string]any{"name": t.Herramienta, "arguments": t.Argumentos})
}
