package main

import (
	"strings"
	"testing"
)

func TestPlanMemory(t *testing.T) {
	var jobs []Job
	for _, raw := range []string{`[{"agente":"a"}]`, `{"plan":[{"agente":"a"}],"memoria":"vigente"}`} {
		s, e := parsePlan(raw, &jobs)
		if e != nil || len(jobs) != 1 || jobs[0].Agente != "a" || (raw[0] == '{' && s != "vigente") {
			t.Fatal(s, jobs, e)
		}
	}
	c := Config{Memoria: "objetivo", Historial: []byte(`["nuevo"]`), Resumir: []byte(`["antiguo"]`)}
	if !strings.Contains(c.planRequest(), "antiguo") || strings.Contains(c.conversation("actual"), "antiguo") || !strings.Contains(c.conversation("actual"), "objetivo") {
		t.Fatal(c)
	}
}
