package main

import (
	"encoding/json"
	"os"
	"testing"
)

func TestLive(t *testing.T) {
	if os.Getenv("ROUTER_LIVE") != "1" {
		t.Skip("requiere sesiones y consume cuota")
	}
	b, e := os.ReadFile("agentes.json")
	if e != nil {
		t.Fatal(e)
	}
	var c Config
	if e = json.Unmarshal(b, &c); e != nil {
		t.Fatal(e)
	}
	for _, id := range []string{"claude", "gemini"} {
		t.Run(id, func(t *testing.T) {
			t.Parallel()
			p := c.Proveedores[id]
			answer, e := p.ask(p.Modelos[0], `No uses herramientas. Responde solo {"resumen":"OK","archivos":{}}`, 0)
			var r Result
			if e != nil || decode(answer, &r) != nil || r.Resumen != "OK" {
				t.Fatalf("error %v, respuesta %.250s", e, answer)
			}
		})
	}
}
