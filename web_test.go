package main

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
)

func TestIsLoopbackAddr(t *testing.T) {
	if !isLoopbackAddr("127.0.0.1:0") || !isLoopbackAddr("localhost:8080") {
		t.Fatal("debe permitir direcciones loopback")
	}
	if isLoopbackAddr("0.0.0.0:8080") || isLoopbackAddr(":8080") {
		t.Fatal("no debe permitir exposición fuera de loopback")
	}
}

func TestWebAuthAndDemoFlow(t *testing.T) {
	dir := t.TempDir()
	srv := &webServer{
		configPath: "agentes.example.json",
		workDir:    dir,
		token:      "test-secret-token",
	}
	h := srv.handler()

	// Sin token -> 401
	req := httptest.NewRequest(http.MethodGet, "http://127.0.0.1:8765/api/config", nil)
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	if rec.Code != http.StatusUnauthorized {
		t.Fatalf("esperaba 401 sin token, obtuve %d", rec.Code)
	}

	// Con token -> 200
	req = httptest.NewRequest(http.MethodGet, "http://127.0.0.1:8765/api/config", nil)
	req.Header.Set("X-Router-Token", srv.token)
	rec = httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	if rec.Code != http.StatusOK {
		t.Fatalf("esperaba 200 con token, obtuve %d: %s", rec.Code, rec.Body.String())
	}

	// Demo chat -> 200 con respuestas y changeId emitido por el servidor
	body := bytes.NewBufferString(`{"prompt":"Hola","team":["claude","gemini"],"demo":true}`)
	req = httptest.NewRequest(http.MethodPost, "http://127.0.0.1:8765/api/chat", body)
	req.Header.Set("X-Router-Token", srv.token)
	rec = httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	if rec.Code != http.StatusOK {
		t.Fatalf("esperaba 200 en demo chat, obtuve %d", rec.Code)
	}
	var res struct {
		Responses []webAgentResponse `json:"responses"`
	}
	if err := json.Unmarshal(rec.Body.Bytes(), &res); err != nil {
		t.Fatal(err)
	}
	if len(res.Responses) != 2 || len(res.Responses[0].Files) == 0 || res.Responses[0].Files[0].ChangeID == "" {
		t.Fatalf("respuestas demo incompletas: %+v", res.Responses)
	}

	// Apply con changeId inexistente -> 404
	bad := bytes.NewBufferString(`{"changeId":"inventado"}`)
	req = httptest.NewRequest(http.MethodPost, "http://127.0.0.1:8765/api/apply", bad)
	req.Header.Set("X-Router-Token", srv.token)
	rec = httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	if rec.Code != http.StatusNotFound {
		t.Fatalf("esperaba 404 con changeId desconocido, obtuve %d", rec.Code)
	}

	// Apply con changeId emitido por el servidor -> 200 (y one-shot: segunda vez 404)
	cid := res.Responses[0].Files[0].ChangeID
	good := bytes.NewBufferString(`{"changeId":"` + cid + `"}`)
	req = httptest.NewRequest(http.MethodPost, "http://127.0.0.1:8765/api/apply", good)
	req.Header.Set("X-Router-Token", srv.token)
	rec = httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	if rec.Code != http.StatusOK {
		t.Fatalf("esperaba 200 al aplicar cambio válido, obtuve %d: %s", rec.Code, rec.Body.String())
	}
	if _, err := os.Stat(filepath.Join(dir, res.Responses[0].Files[0].Path)); err != nil {
		t.Fatalf("archivo no escrito en workDir: %v", err)
	}
}

func TestWebRejectsForeignOriginAndHost(t *testing.T) {
	srv := &webServer{configPath: "agentes.example.json", workDir: t.TempDir(), token: "tok"}
	h := srv.handler()

	req := httptest.NewRequest(http.MethodGet, "http://127.0.0.1:8765/api/config", nil)
	req.Header.Set("X-Router-Token", "tok")
	req.Header.Set("Origin", "https://evil.example")
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	if rec.Code != http.StatusUnauthorized {
		t.Fatalf("esperaba 401 con Origin externo, obtuve %d", rec.Code)
	}

	req2 := httptest.NewRequest(http.MethodGet, "http://evil.local:8765/api/config", nil)
	req2.Header.Set("X-Router-Token", "tok")
	rec2 := httptest.NewRecorder()
	h.ServeHTTP(rec2, req2)
	if rec2.Code != http.StatusUnauthorized {
		t.Fatalf("esperaba 401 con Host no loopback, obtuve %d", rec2.Code)
	}
}

func TestParsePanelOutputRegistersChanges(t *testing.T) {
	srv := &webServer{configPath: "agentes.example.json", workDir: t.TempDir(), token: "tok"}
	raw := []byte("{\"agente\":\"claude\",\"resumen\":\"Listo\",\"archivos\":{\"a.txt\":\"hola\"}}\n")
	out := srv.parsePanelOutput(raw, srv.workDir, "codex")
	if len(out) != 1 || out[0].Agent != "claude" || len(out[0].Files) != 1 || out[0].Files[0].ChangeID == "" {
		t.Fatalf("parsePanelOutput inválido: %+v", out)
	}
}

func TestWebProjectSwitchingWritesToSelectedProject(t *testing.T) {
	base := t.TempDir()
	projDir := filepath.Join(base, "mi-app")
	if err := os.MkdirAll(projDir, 0o755); err != nil {
		t.Fatal(err)
	}
	t.Setenv("ROUTER_IA_PROJECTS_DIR", base)
	srv := &webServer{configPath: "agentes.example.json", workDir: t.TempDir(), token: "tok"}
	h := srv.handler()

	body := bytes.NewBufferString(`{"prompt":"Hola","project":"mi-app","team":["claude"],"demo":true}`)
	req := httptest.NewRequest(http.MethodPost, "http://127.0.0.1:8765/api/chat", body)
	req.Header.Set("X-Router-Token", "tok")
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	if rec.Code != http.StatusOK {
		t.Fatalf("esperaba 200 con proyecto válido, obtuve %d: %s", rec.Code, rec.Body.String())
	}
	var res struct {
		Responses []webAgentResponse `json:"responses"`
	}
	_ = json.Unmarshal(rec.Body.Bytes(), &res)
	cid := res.Responses[0].Files[0].ChangeID

	applyReq := httptest.NewRequest(http.MethodPost, "http://127.0.0.1:8765/api/apply", bytes.NewBufferString(`{"changeId":"`+cid+`"}`))
	applyReq.Header.Set("X-Router-Token", "tok")
	applyRec := httptest.NewRecorder()
	h.ServeHTTP(applyRec, applyReq)
	if applyRec.Code != http.StatusOK {
		t.Fatalf("esperaba 200 al aplicar en mi-app, obtuve %d: %s", applyRec.Code, applyRec.Body.String())
	}
	if _, err := os.Stat(filepath.Join(projDir, res.Responses[0].Files[0].Path)); err != nil {
		t.Fatalf("el archivo no se escribió en la carpeta del proyecto mi-app: %v", err)
	}
}

func TestSafeWriteInWorkDirBlocksSymlinkBeforeMkdir(t *testing.T) {
	workDir := t.TempDir()
	outside := t.TempDir()
	link := filepath.Join(workDir, "escape")
	if err := os.Symlink(outside, link); err != nil {
		t.Skip(err)
	}
	err := safeWriteInWorkDir(workDir, "escape/nested/pwn.txt", "boom")
	if err == nil {
		t.Fatal("esperaba error al escribir por un symlink")
	}
	if _, statErr := os.Stat(filepath.Join(outside, "nested")); !os.IsNotExist(statErr) {
		t.Fatalf("MkdirAll creó un directorio fuera del proyecto: %v", statErr)
	}
}
