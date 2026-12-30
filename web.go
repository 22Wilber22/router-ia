package main

import (
	"bufio"
	"bytes"
	"crypto/rand"
	"crypto/subtle"
	_ "embed"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"sort"
	"strings"
	"sync"
)

//go:embed web/index.html
var webIndexHTML []byte

type webPendingFile struct {
	WorkDir string
	Path    string
	Content string
}

type webServer struct {
	configPath string
	workDir    string
	token      string
	mu         sync.Mutex
	pending    map[string]webPendingFile
}

type webChatRequest struct {
	Prompt   string   `json:"prompt"`
	Project  string   `json:"project"`
	Director string   `json:"director"`
	Team     []string `json:"team"`
	Demo     bool     `json:"demo"`
	Skills   []string `json:"skills"`
	MCP      string   `json:"mcp"`
}

type webDiffFile struct {
	ChangeID string `json:"changeId"`
	Path     string `json:"path"`
	Diff     string `json:"diff"`
}

type webAgentResponse struct {
	Agent   string        `json:"agent"`
	Model   string        `json:"model"`
	Summary string        `json:"summary"`
	Files   []webDiffFile `json:"files,omitempty"`
}

type webApplyRequest struct {
	ChangeID string `json:"changeId"`
}

func isLoopbackAddr(addr string) bool {
	host, _, err := net.SplitHostPort(addr)
	if err != nil {
		return false
	}
	if host == "localhost" {
		return true
	}
	ip := net.ParseIP(host)
	return ip != nil && ip.IsLoopback()
}

func newSessionToken() (string, error) {
	b := make([]byte, 32)
	if _, err := rand.Read(b); err != nil {
		return "", err
	}
	return hex.EncodeToString(b), nil
}

func (s *webServer) listProjects() map[string]string {
	projects := map[string]string{
		"General": s.workDir,
	}
	base := strings.TrimSpace(os.Getenv("ROUTER_IA_PROJECTS_DIR"))
	if base == "" {
		if home, err := os.UserHomeDir(); err == nil {
			base = filepath.Join(home, "Documents", "Codex")
		}
	}
	if base != "" {
		if entries, err := os.ReadDir(base); err == nil {
			for _, e := range entries {
				if e.IsDir() && !strings.HasPrefix(e.Name(), ".") {
					projects[e.Name()] = filepath.Join(base, e.Name())
				}
			}
		}
	}
	return projects
}

func (s *webServer) resolveProjectDir(name string) (string, error) {
	if name == "" || name == "General" {
		return s.workDir, nil
	}
	projects := s.listProjects()
	dir, ok := projects[name]
	if !ok {
		return "", fmt.Errorf("proyecto desconocido: %s", name)
	}
	return dir, nil
}

func (s *webServer) registerChange(workDir, path, content string) (string, error) {
	id, err := newSessionToken()
	if err != nil {
		return "", err
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.pending == nil {
		s.pending = map[string]webPendingFile{}
	}
	s.pending[id] = webPendingFile{WorkDir: workDir, Path: path, Content: content}
	return id, nil
}

func (s *webServer) takeChange(id string) (webPendingFile, bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	item, ok := s.pending[id]
	if ok {
		delete(s.pending, id)
	}
	return item, ok
}

func (s *webServer) loadConfig() (Config, error) {
	path := s.configPath
	b, err := os.ReadFile(path)
	if errors.Is(err, os.ErrNotExist) {
		alt := filepath.Join(filepath.Dir(path), "agentes.example.json")
		b, err = os.ReadFile(alt)
	}
	if err != nil {
		return Config{}, err
	}
	var c Config
	if err := json.Unmarshal(b, &c); err != nil {
		return Config{}, err
	}
	return c, nil
}

func (s *webServer) authorized(r *http.Request) bool {
	if !isLoopbackAddr(r.Host) {
		return false
	}
	if origin := r.Header.Get("Origin"); origin != "" && origin != "http://"+r.Host {
		return false
	}
	got := r.Header.Get("X-Router-Token")
	if len(got) != len(s.token) {
		return false
	}
	return subtle.ConstantTimeCompare([]byte(got), []byte(s.token)) == 1
}

func writeJSON(w http.ResponseWriter, code int, v any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(code)
	_ = json.NewEncoder(w).Encode(v)
}

func safeWriteInWorkDir(workDir, relPath, content string) error {
	clean := filepath.Clean(relPath)
	if clean == "" || clean == "." || filepath.IsAbs(clean) || clean == ".." || strings.HasPrefix(clean, ".."+string(os.PathSeparator)) {
		return fmt.Errorf("ruta inválida: %s", relPath)
	}
	rootAbs, err := filepath.Abs(workDir)
	if err != nil {
		return err
	}
	rootReal, err := filepath.EvalSymlinks(rootAbs)
	if err != nil {
		return err
	}
	// Verifica cada segmento existente antes de crear directorios para evitar escapes por symlink.
	cur := rootReal
	for _, seg := range strings.Split(filepath.ToSlash(clean), "/") {
		if seg == "" || seg == "." || seg == ".." {
			return fmt.Errorf("ruta inválida: %s", relPath)
		}
		cur = filepath.Join(cur, seg)
		fi, err := os.Lstat(cur)
		if err != nil {
			if os.IsNotExist(err) {
				break
			}
			return err
		}
		if fi.Mode()&os.ModeSymlink != 0 {
			return fmt.Errorf("enlace simbólico no permitido: %s", relPath)
		}
	}
	target := filepath.Join(rootReal, clean)
	rel, err := filepath.Rel(rootReal, target)
	if err != nil || strings.HasPrefix(rel, "..") || filepath.IsAbs(rel) {
		return fmt.Errorf("ruta fuera del proyecto: %s", relPath)
	}
	if err := os.MkdirAll(filepath.Dir(target), 0o755); err != nil {
		return err
	}
	parentReal, err := filepath.EvalSymlinks(filepath.Dir(target))
	if err != nil {
		return err
	}
	parentRel, err := filepath.Rel(rootReal, parentReal)
	if err != nil || strings.HasPrefix(parentRel, "..") {
		return fmt.Errorf("enlace simbólico fuera del proyecto: %s", relPath)
	}
	return os.WriteFile(target, []byte(content), 0o644)
}

func (s *webServer) parsePanelOutput(raw []byte, workDir, fallbackAgent string) []webAgentResponse {
	var responses []webAgentResponse
	byAgent := map[string]int{}
	var plainLines []string
	sc := bufio.NewScanner(bytes.NewReader(raw))
	sc.Buffer(make([]byte, 64*1024), 4*1024*1024)
	for sc.Scan() {
		line := strings.TrimSpace(sc.Text())
		if line == "" {
			continue
		}
		var ev map[string]any
		if err := json.Unmarshal([]byte(line), &ev); err != nil {
			plainLines = append(plainLines, line)
			continue
		}
		agent, _ := ev["agente"].(string)
		summary, _ := ev["resumen"].(string)
		if agent == "" && summary == "" {
			continue
		}
		model, _ := ev["modelo"].(string)
		var files []webDiffFile
		if arch, ok := ev["archivos"].(map[string]any); ok {
			for p, v := range arch {
				content, ok := v.(string)
				if !ok {
					continue
				}
				cid, err := s.registerChange(workDir, p, content)
				if err != nil {
					continue
				}
				diffLines := strings.Split(strings.TrimRight(content, "\n"), "\n")
				for i, ln := range diffLines {
					diffLines[i] = "+" + ln
				}
				files = append(files, webDiffFile{ChangeID: cid, Path: p, Diff: strings.Join(diffLines, "\n")})
			}
		}
		item := webAgentResponse{Agent: agent, Model: model, Summary: summary, Files: files}
		if idx, exists := byAgent[agent]; exists {
			responses[idx] = item
		} else {
			byAgent[agent] = len(responses)
			responses = append(responses, item)
		}
	}
	if len(responses) == 0 && len(plainLines) > 0 {
		responses = append(responses, webAgentResponse{
			Agent:   fallbackAgent,
			Model:   "router",
			Summary: strings.Join(plainLines, "\n"),
		})
	}
	return responses
}

func (s *webServer) handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/" {
			http.NotFound(w, r)
			return
		}
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		w.Header().Set("X-Content-Type-Options", "nosniff")
		w.Header().Set("X-Frame-Options", "DENY")
		w.Header().Set("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'")
		_, _ = w.Write(webIndexHTML)
	})

	mux.HandleFunc("/api/config", func(w http.ResponseWriter, r *http.Request) {
		if !s.authorized(r) {
			writeJSON(w, http.StatusUnauthorized, map[string]string{"error": "Token inválido"})
			return
		}
		c, err := s.loadConfig()
		if err != nil {
			writeJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
			return
		}
		providers := map[string]map[string]any{}
		for name, p := range c.Proveedores {
			providers[name] = map[string]any{"modelos": p.Modelos}
		}
		mcpNames := make([]string, 0, len(c.MCP))
		for name := range c.MCP {
			mcpNames = append(mcpNames, name)
		}
		projMap := s.listProjects()
		projNames := make([]string, 0, len(projMap))
		for name := range projMap {
			if name != "General" {
				projNames = append(projNames, name)
			}
		}
		sort.Strings(projNames)
		projNames = append([]string{"General"}, projNames...)
		writeJSON(w, http.StatusOK, map[string]any{
			"director":    c.Director,
			"equipo":      c.Equipo,
			"skills":      c.Skills,
			"proveedores": providers,
			"mcp":         mcpNames,
			"projects":    projNames,
			"projectDirs": projMap,
			"cwd":         s.workDir,
		})
	})

	mux.HandleFunc("/api/chat", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			writeJSON(w, http.StatusMethodNotAllowed, map[string]string{"error": "Método no permitido"})
			return
		}
		if !s.authorized(r) {
			writeJSON(w, http.StatusUnauthorized, map[string]string{"error": "Token inválido"})
			return
		}
		var req webChatRequest
		if err := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<20)).Decode(&req); err != nil {
			writeJSON(w, http.StatusBadRequest, map[string]string{"error": "Solicitud inválida"})
			return
		}
		if strings.TrimSpace(req.Prompt) == "" {
			writeJSON(w, http.StatusBadRequest, map[string]string{"error": "El mensaje está vacío"})
			return
		}
		targetDir, err := s.resolveProjectDir(req.Project)
		if err != nil {
			writeJSON(w, http.StatusBadRequest, map[string]string{"error": err.Error()})
			return
		}
		c, err := s.loadConfig()
		if err != nil {
			writeJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
			return
		}
		team := req.Team
		if len(team) == 0 {
			team = c.Equipo
		}
		if req.Demo {
			responses := make([]webAgentResponse, 0, len(team))
			for _, id := range team {
				model := "demo"
				if p, ok := c.Proveedores[id]; ok && len(p.Modelos) > 0 {
					model = p.Modelos[0]
				}
				sampleCode := fmt.Sprintf("func saludar(nombre string) string {\n\treturn \"Hola, \" + nombre + \" desde %s\"\n}\n", id)
				summary := fmt.Sprintf("Propuesta simulada de **%s** para: `%s`.\n\n- Dividí la lógica en una función pequeña y fácil de probar.\n- Podés revisar el diff abajo antes de guardarlo.\n\n```go\n%s```", id, req.Prompt, sampleCode)
				fileName := "demo-" + id + ".go"
				diff := "+package main\n+\n+func saludar(nombre string) string {\n+\treturn \"Hola, \" + nombre + \" desde " + id + "\"\n+}"
				cid, err := s.registerChange(targetDir, fileName, "package main\n\n"+sampleCode)
				if err != nil {
					writeJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
					return
				}
				responses = append(responses, webAgentResponse{
					Agent:   id,
					Model:   model,
					Summary: summary,
					Files:   []webDiffFile{{ChangeID: cid, Path: fileName, Diff: diff}},
				})
			}
			writeJSON(w, http.StatusOK, map[string]any{"responses": responses, "cwd": targetDir})
			return
		}

		exe, err := os.Executable()
		if err != nil {
			writeJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
			return
		}
		cfgAbs, err := filepath.Abs(s.configPath)
		if err != nil {
			cfgAbs = s.configPath
		}
		args := []string{"-config", cfgAbs, "-panel", "-web-events"}
		if req.Director != "" {
			args = append(args, "-director", req.Director)
		}
		if len(team) > 0 {
			args = append(args, "-equipo", strings.Join(team, ","))
		}
		if req.MCP != "" {
			args = append(args, "-mcp", req.MCP)
		}
		prompt := req.Prompt
		var activeSkills []string
		for _, sk := range req.Skills {
			if trimmed := strings.TrimSpace(sk); trimmed != "" {
				activeSkills = append(activeSkills, trimmed)
			}
		}
		if len(activeSkills) > 0 {
			prompt = "Instrucciones adicionales:\n" + strings.Join(activeSkills, "\n") + "\n\nSolicitud:\n" + req.Prompt
		}
		args = append(args, "--", prompt)
		cmd := exec.Command(exe, args...)
		cmd.Dir = targetDir
		out, err := cmd.CombinedOutput()
		if err != nil {
			writeJSON(w, http.StatusBadGateway, map[string]string{"error": strings.TrimSpace(string(out))})
			return
		}
		responses := s.parsePanelOutput(out, targetDir, req.Director)
		writeJSON(w, http.StatusOK, map[string]any{"responses": responses, "cwd": targetDir})
	})

	mux.HandleFunc("/api/apply", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			writeJSON(w, http.StatusMethodNotAllowed, map[string]string{"error": "Método no permitido"})
			return
		}
		if !s.authorized(r) {
			writeJSON(w, http.StatusUnauthorized, map[string]string{"error": "Token inválido"})
			return
		}
		var req webApplyRequest
		if err := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<16)).Decode(&req); err != nil {
			writeJSON(w, http.StatusBadRequest, map[string]string{"error": "Solicitud inválida"})
			return
		}
		item, ok := s.takeChange(req.ChangeID)
		if !ok {
			writeJSON(w, http.StatusNotFound, map[string]string{"error": "Cambio no encontrado o ya aplicado"})
			return
		}
		if err := safeWriteInWorkDir(item.WorkDir, item.Path, item.Content); err != nil {
			writeJSON(w, http.StatusBadRequest, map[string]string{"error": err.Error()})
			return
		}
		writeJSON(w, http.StatusOK, map[string]string{"status": "ok", "path": item.Path})
	})

	return mux
}

func openBrowser(url string) {
	var cmd *exec.Cmd
	switch runtime.GOOS {
	case "darwin":
		cmd = exec.Command("open", url)
	case "windows":
		cmd = exec.Command("rundll32", "url.dll,FileProtocolHandler", url)
	default:
		cmd = exec.Command("xdg-open", url)
	}
	_ = cmd.Start()
}

func runWeb(configPath, addr string, noOpen bool) error {
	if !isLoopbackAddr(addr) {
		return fmt.Errorf("dirección no permitida %q: solo se permite loopback (127.0.0.1 o localhost)", addr)
	}
	token, err := newSessionToken()
	if err != nil {
		return err
	}
	cwd, err := os.Getwd()
	if err != nil {
		return err
	}
	ln, err := net.Listen("tcp", addr)
	if err != nil {
		return err
	}
	srv := &webServer{configPath: configPath, workDir: cwd, token: token, pending: map[string]webPendingFile{}}
	url := fmt.Sprintf("http://%s/?token=%s", ln.Addr().String(), token)
	fmt.Println("Router IA Web listo en:", url)
	if !noOpen {
		openBrowser(url)
	}
	return http.Serve(ln, srv.handler())
}
