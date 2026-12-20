package main

import (
	"strings"
	"testing"
)

func TestTokens(t *testing.T) {
	for kind, raw := range map[string]string{
		"codex":  `{"type":"item.completed","item":{"type":"agent_message","text":"ok"}} {"type":"turn.completed","usage":{"input_tokens":10,"cached_input_tokens":5,"output_tokens":2}}`,
		"claude": `{"result":"ok","usage":{"input_tokens":2,"cache_creation_input_tokens":3,"cache_read_input_tokens":5,"output_tokens":2}}`,
		"agy":    `{"event":"result","result":{"response":"ok","usage":{"total_tokens":12,"input_tokens":10,"output_tokens":2}}}`,
	} {
		answer, n, e := cliAnswer(kind, []byte(raw))
		if e != nil || answer != "ok" || n != 12 {
			t.Fatal(kind, n, e)
		}
	}
}
func TestRedistribute(t *testing.T) {
	limit := 1000
	p := Provider{Limite: &limit, meter: &Meter{used: 1000}}
	c := Config{Proveedores: map[string]Provider{"a": p, "b": {}}}
	jobs := []Job{{"a", "x", "primera"}, {"b", "y", "segunda"}}
	if _, e := redistribute(c, "", jobs[:1]); e == nil {
		t.Fatal("saldo agotado")
	}
	r, e := redistribute(c, "", jobs)
	if e != nil || len(r) != 1 || r[0].Agente != "b" || !strings.Contains(r[0].Tarea, "primera") {
		t.Fatal(r, e)
	}
}
