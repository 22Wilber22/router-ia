package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"testing"
)

func TestSave(t *testing.T) {
	t.Chdir(t.TempDir())
	if save("a", "uno", nil) != nil || save("a", "dos", nil) == nil || save("a", "dos", map[string]string{"a": "otro"}) == nil {
		t.Fatal("protección")
	}
	if e := save("a", "dos", map[string]string{"a": "uno"}); e != nil {
		t.Fatal(e)
	}
	os.Symlink(".", "link")
	for _, name := range []string{"../a", ".git/config", "link/a", "/tmp/a"} {
		if validPath(name) == nil {
			t.Fatal(name)
		}
	}
}
func TestProvider(t *testing.T) {
	s := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body map[string]any
		json.NewDecoder(r.Body).Decode(&body)
		if body["max_tokens"] != float64(300) {
			t.Error(body)
		}
		fmt.Fprint(w, `{"choices":[{"message":{"content":"ok"}}]}`)
	}))
	defer s.Close()
	got, e := (Provider{URL: s.URL}).ask("modelo", "hola", 300)
	if e != nil || got != "ok" {
		t.Fatal(got, e)
	}
}
