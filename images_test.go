package main

import (
	"bytes"
	"encoding/base64"
	"image"
	"image/color"
	"image/png"
	"os"
	"strings"
	"testing"
)

func TestImages(t *testing.T) {
	var buf bytes.Buffer
	pic := image.NewRGBA(image.Rect(0, 0, 96, 96))
	for y := 0; y < 96; y++ {
		for x := 0; x < 96; x++ {
			pic.Set(x, y, color.RGBA{0, 0, 255, 255})
		}
	}
	png.Encode(&buf, pic)
	images := []string{base64.StdEncoding.EncodeToString(buf.Bytes())}
	if validateImages(images) != nil || validateImages([]string{"bad"}) == nil {
		t.Fatal("validation")
	}
	for _, kind := range []string{"codex", "claude", "agy"} {
		t.Run(kind, func(t *testing.T) {
			p := Provider{Tipo: kind, images: images}
			args, input, e := p.cliInput(t.TempDir(), "prueba", nil)
			if e != nil {
				t.Fatal(e)
			}
			switch kind {
			case "codex":
				if len(args) != 3 || args[0] != "--image" {
					t.Fatal(args)
				}
			case "agy":
				if !strings.Contains(input, "imagen-1.png") {
					t.Fatal(input)
				}
			case "claude":
				if !strings.Contains(input, images[0]) {
					t.Fatal(input)
				}
			}
			if os.Getenv("ROUTER_IMAGE_TEST") == "1" {
				model := map[string]string{"codex": "default", "claude": "haiku", "agy": "gemini-helium-low"}[kind]
				answer, err := p.ask(model, "Indica solo el color de la imagen en español. Si no la ves responde NO.", 0)
				t.Log(answer)
				if err != nil || !strings.Contains(strings.ToLower(answer), "azul") {
					t.Fatal(err, answer)
				}
			}
		})
	}
}
