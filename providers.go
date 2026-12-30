package main

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"os/exec"
	"strings"
	"time"
)

type Provider struct {
	images                 []string
	URL, Clave, Tipo       string
	Modelos                []string
	Salida, Usado, Reserva int
	Limite                 *int
	meter                  *Meter
}

func encode(v any) string { b, _ := json.Marshal(v); return string(b) }
func (p Provider) cli() bool {
	return p.Tipo == "claude" || p.Tipo == "agy" || p.Tipo == "codex"
}

func (p Provider) ask(model, prompt string, limit int) (string, error) {
	room := p.room(prompt)
	if room == 0 {
		return "", fmt.Errorf("presupuesto insuficiente para %s", model)
	}
	if room > 0 {
		if !p.cli() {
			limit = min(limit, room)
		}
		prompt += fmt.Sprintf("\nPresupuesto orientativo de respuesta: %d tokens como máximo.", room)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Minute)
	defer cancel()
	if p.cli() {
		var args []string
		switch p.Tipo {
		case "codex":
			args = []string{"exec", "--json", "--ignore-user-config", "--ephemeral", "--skip-git-repo-check", "-s", "read-only"}
		case "claude":
			args = []string{"-p", "--tools", "", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence"}
			if len(p.images) == 0 {
				args = append(args, "--output-format", "json")
			}
		case "agy":
			args = []string{"--sandbox", "--disable-slash-commands", "--input-format", "stream-json", "--output-format", "stream-json"}
		}
		if model != "default" {
			args = append(args, "--model", model)
		}
		dir, e := os.MkdirTemp("", "router-")
		if e != nil {
			return "", e
		}
		defer os.RemoveAll(dir)
		args, input, e := p.cliInput(dir, prompt, args)
		if e != nil {
			return "", e
		}
		cmd := exec.CommandContext(ctx, p.Tipo, args...)
		cmd.Dir = dir
		cmd.Env = safeEnv()
		cmd.Stdin = strings.NewReader(input)
		cmd.Stderr = os.Stderr
		b, e := cmd.Output()
		answer, tokens, parseErr := cliAnswer(p.Tipo, b)
		if tokens > 0 || e == nil {
			p.record(tokens, prompt, answer)
		}
		if e != nil {
			return "", fmt.Errorf("%s: %w %.300s", p.Tipo, e, b)
		}
		return answer, parseErr
	}
	body := map[string]any{"model": model, "messages": []map[string]any{{"role": "user", "content": p.content(prompt)}}, "max_tokens": limit}
	req, e := http.NewRequestWithContext(ctx, "POST", p.URL, bytes.NewBufferString(encode(body)))
	if e != nil {
		return "", e
	}
	req.Header.Set("Content-Type", "application/json")
	key := os.Getenv(p.Clave)
	if p.Tipo == "anthropic" {
		req.Header.Set("anthropic-version", "2023-06-01")
		req.Header.Set("x-api-key", key)
	} else if key != "" {
		req.Header.Set("Authorization", "Bearer "+key)
	}
	client := http.Client{CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	res, e := client.Do(req)
	if e != nil {
		return "", e
	}
	defer res.Body.Close()
	if res.StatusCode != 200 {
		b, _ := io.ReadAll(io.LimitReader(res.Body, 512))
		return "", fmt.Errorf("%s %q", res.Status, b)
	}
	var data struct {
		Choices []struct{ Message struct{ Content string } }
		Content []struct{ Text string }
		Usage   Usage
	}
	if e = json.NewDecoder(res.Body).Decode(&data); e != nil {
		return "", e
	}

	if len(data.Choices) > 0 {
		p.record(data.Usage.count(), prompt, data.Choices[0].Message.Content)
		return data.Choices[0].Message.Content, nil
	}
	if len(data.Content) > 0 {
		p.record(data.Usage.count(), prompt, data.Content[0].Text)
		return data.Content[0].Text, nil
	}
	return "", fmt.Errorf("sin respuesta de %s", model)
}

// Lista blanca de variables para no filtrar claves API a subprocesos externos.
func safeEnv() []string {
	return []string{
		"PATH=" + os.Getenv("PATH"),
		"HOME=" + os.Getenv("HOME"),
		"USER=" + os.Getenv("USER"),
		"LOGNAME=" + os.Getenv("LOGNAME"),
		"TMPDIR=" + os.TempDir(),
		"LANG=en_US.UTF-8",
	}
}
