package main

import (
	"bytes"
	"encoding/base64"
	"fmt"
	"image/png"
	"os"
	"path/filepath"
)

func validateImages(images []string) error {
	if len(images) > 5 {
		return fmt.Errorf("máximo cinco imágenes")
	}
	for _, s := range images {
		if len(s) > base64.StdEncoding.EncodedLen(5000000) {
			return fmt.Errorf("imagen demasiado grande")
		}
		b, e := base64.StdEncoding.DecodeString(s)
		if e != nil {
			return e
		}
		cfg, e := png.DecodeConfig(bytes.NewReader(b))
		if e != nil || cfg.Width > 2048 || cfg.Height > 2048 {
			return fmt.Errorf("PNG inválido o mayor a 2048 px")
		}
	}
	return nil
}

func (p Provider) content(prompt string) any {
	if len(p.images) == 0 {
		return prompt
	}
	parts := []any{map[string]string{"type": "text", "text": prompt}}
	for _, s := range p.images {
		if p.Tipo == "claude" || p.Tipo == "anthropic" {
			parts = append(parts, map[string]any{"type": "image", "source": map[string]string{"type": "base64", "media_type": "image/png", "data": s}})
		} else {
			parts = append(parts, map[string]any{"type": "image_url", "image_url": map[string]string{"url": "data:image/png;base64," + s}})
		}
	}
	return parts
}

func (p Provider) cliInput(dir, prompt string, args []string) ([]string, string, error) {
	if p.Tipo == "claude" && len(p.images) > 0 {
		args = append(args, "--input-format", "stream-json", "--output-format", "stream-json", "--verbose")
		return args, encode(map[string]any{"type": "user", "message": map[string]any{"role": "user", "content": p.content(prompt)}}) + "\n", nil
	}
	for i, s := range p.images {
		path := filepath.Join(dir, fmt.Sprintf("imagen-%d.png", i+1))
		b, e := base64.StdEncoding.DecodeString(s)
		if e != nil {
			return nil, "", e
		}
		if e = os.WriteFile(path, b, 0600); e != nil {
			return nil, "", e
		}
		if p.Tipo == "codex" {
			args = append(args, "--image", path)
		} else {
			prompt += "\nAdjunto: @" + filepath.Base(path)
		}
	}
	if p.Tipo == "agy" {
		rule := "No uses herramientas. "
		if len(p.images) > 0 {
			rule = "Usa solo la herramienta de visualización para leer los PNG adjuntos en el directorio actual antes de responder. Si no puedes verlos, indícalo. "
		}
		prompt = encode(map[string]any{"event": "user", "message": map[string]string{"content": rule + prompt}}) + "\n"
	}
	if p.Tipo == "codex" {
		args = append(args, "-")
	}
	return args, prompt, nil
}
