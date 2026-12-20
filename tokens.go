package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"strings"
	"unicode/utf8"
)

type Usage struct {
	Total      int `json:"total_tokens"`
	Input      int `json:"input_tokens"`
	Output     int `json:"output_tokens"`
	Read       int `json:"cache_read_input_tokens"`
	Write      int `json:"cache_creation_input_tokens"`
	Prompt     int `json:"prompt_tokens"`
	Completion int `json:"completion_tokens"`
}

func (u Usage) count() int {
	if u.Total > 0 {
		return u.Total
	}
	return u.Input + u.Output + u.Read + u.Write + u.Prompt + u.Completion
}

// shortcut: texto visible sin contexto interno, sustituir cuando el proveedor informe uso.
func estimate(s string) int { return (utf8.RuneCountInString(s) + 2) / 3 }

type Meter struct {
	id    string
	used  int
	panel bool
}

func (p Provider) remaining() int {
	if p.Limite == nil {
		return -1
	}
	return max(0, *p.Limite-p.meter.used)
}
func (p Provider) room(prompt string) int {
	if p.Limite == nil {
		return -1
	}
	return max(0, p.remaining()-estimate(prompt)-128-p.Reserva)
}

func (p Provider) record(tokens int, prompt, answer string) {
	if p.meter == nil {
		return
	}
	approx := tokens <= 0
	if approx {
		tokens = estimate(prompt) + estimate(answer)
	}
	p.meter.used += tokens
	if p.meter.panel {
		fmt.Println(encode(map[string]any{"proveedor": p.meter.id, "tokens": tokens, "estimado": approx}))
	} else {
		fmt.Printf("%s · %d tokens (estimado %t)\n", p.meter.id, tokens, approx)
	}
}

func cliAnswer(kind string, b []byte) (string, int, error) {
	if kind == "claude" {
		// Con imágenes, Claude emite eventos antes del resultado final.
		b = bytes.TrimSpace(b)
		if i := bytes.LastIndexByte(b, '\n'); i >= 0 {
			b = b[i+1:]
		}
		var data struct {
			Result  string
			Usage   Usage
			IsError bool `json:"is_error"`
		}
		if err := json.Unmarshal(b, &data); err != nil {
			return "", 0, err
		}
		if data.IsError {
			return "", data.Usage.count(), fmt.Errorf("Claude: %.300s", data.Result)
		}
		return data.Result, data.Usage.count(), nil
	}
	dec := json.NewDecoder(bytes.NewReader(b))
	var text string
	total := 0
	for dec.More() {
		var ev struct {
			Type, Event string
			Usage       Usage
			Item        struct{ Type, Text string }
			Result      struct {
				Response string
				Usage    Usage
			}
		}
		if err := dec.Decode(&ev); err != nil {
			return "", total, err
		}
		if ev.Event == "result" {
			return ev.Result.Response, ev.Result.Usage.count(), nil
		}
		if ev.Type == "turn.completed" {
			total += ev.Usage.count()
		}
		if ev.Type == "item.completed" && ev.Item.Type == "agent_message" {
			text = ev.Item.Text
		}
	}
	if strings.TrimSpace(text) == "" {
		return "", total, fmt.Errorf("%s sin resultado", kind)
	}
	return text, total, nil
}

// El director puede haber agotado su saldo al crear el plan.
func redistribute(c Config, context string, jobs []Job) ([]Job, error) {
	for len(jobs) > 0 {
		blocked, best, capacity := -1, -1, 0
		for i, j := range jobs {
			room := c.Proveedores[j.Agente].room(workPrompt(context, jobs, j))
			if room == 0 {
				blocked = i
				continue
			}
			if room < 0 || room > capacity {
				best, capacity = i, room
				if room < 0 {
					capacity = int(^uint(0) >> 1)
				}
			}
		}
		if blocked < 0 {
			return jobs, nil
		}
		if best < 0 {
			break
		}
		jobs[best].Tarea += "\nTambién realiza: " + jobs[blocked].Tarea
		jobs = append(jobs[:blocked], jobs[blocked+1:]...)
	}
	return nil, fmt.Errorf("saldo insuficiente para ejecutar el plan")
}
