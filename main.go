package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"log"
	"os"
	"path/filepath"
	"slices"
	"strconv"
	"strings"
	"sync"
)

type Config struct {
	Memoria        string
	Resumir        json.RawMessage
	Hasta          int
	Historial      json.RawMessage
	Imagenes       []string
	Revalidar      bool
	Director       string
	Equipo, Skills []string
	MCP            map[string]Tool
	Proveedores    map[string]Provider
}
type Job struct{ Agente, Modelo, Tarea string }
type Result struct {
	Resumen  string
	Archivos map[string]string
}

func check(e error) {
	if e != nil {
		log.Fatal(e)
	}
}
func require(ok bool, msg string) {
	if !ok {
		log.Fatal(msg)
	}
}
func decode(s string, v any) error {
	s = strings.TrimSpace(s)
	s = strings.TrimPrefix(s, "```json")
	s = strings.TrimPrefix(s, "```")
	return json.Unmarshal([]byte(strings.TrimSuffix(s, "```")), v)
}
func main() {
	config := flag.String("config", "agentes.json", "configuración de confianza")
	director := flag.String("director", "", "proveedor que planifica")
	team := flag.String("equipo", "", "agentes separados por comas")
	files := flag.String("leer", "", "archivos del proyecto separados por comas")
	tool := flag.String("mcp", "", "consulta MCP configurada")
	demo := flag.Bool("demo", false, "simulación sin IA")
	apply := flag.Bool("aplicar", false, "confirmar cada escritura")
	ui := flag.Bool("panel", false, "eventos JSON para la interfaz")
	webEvents := flag.Bool("web-events", false, "incluir archivos propuestos en eventos JSON")
	web := flag.Bool("web", false, "iniciar interfaz web local en 127.0.0.1")
	webAddr := flag.String("addr", "127.0.0.1:0", "dirección local para -web")
	noOpen := flag.Bool("no-open", false, "no abrir navegador automáticamente")
	flag.Parse()
	if *web {
		check(runWeb(*config, *webAddr, *noOpen))
		return
	}
	goal := strings.Join(flag.Args(), " ")
	require(goal != "", "Indica una tarea")
	b, e := os.ReadFile(*config)
	check(e)
	var c Config
	check(json.Unmarshal(b, &c))
	check(validateImages(c.Imagenes))
	if *director != "" {
		c.Director = *director
	}
	if *team != "" {
		c.Equipo = strings.Split(*team, ",")
	}
	require(len(c.Equipo) > 0, "Equipo vacío")
	models := map[string][]string{}
	for _, id := range append(slices.Clone(c.Equipo), c.Director) {
		p, ok := c.Proveedores[id]
		require(ok && len(p.Modelos) > 0 && (p.Salida >= 2 || p.cli()), "Proveedor inválido "+id)
		if !*demo && p.Clave != "" {
			require(os.Getenv(p.Clave) != "", "Falta "+p.Clave)
		}
		require(p.Reserva >= 0 && p.Usado >= 0 && (p.Limite == nil || *p.Limite >= 0), "Presupuesto inválido")
		p.images = c.Imagenes
		p.meter = &Meter{id, p.Usado, *ui}
		c.Proveedores[id] = p
		models[id] = p.Modelos
	}
	if !slices.Contains(c.Equipo, c.Director) {
		delete(models, c.Director)
	}
	original := map[string]string{}
	for _, name := range strings.Split(*files, ",") {
		if name == "" {
			continue
		}
		check(validPath(name))
		data, e := os.ReadFile(name)
		check(e)
		original[name] = string(data)
	}
	task := goal + "\nSkills " + encode(c.Skills) + "\nArchivos " + encode(original)
	if *tool != "" {
		require(!*demo, "Demo sin MCP")
		out, e := c.MCP[*tool].call()
		check(e)
		task += "\nDatos MCP " + out
	}
	context := c.conversation(task)
	d := c.Proveedores[c.Director]
	remaining := map[string]int{}
	for id := range models {
		p := c.Proveedores[id]
		if p.room(context) <= 256 && p.Limite != nil {
			delete(models, id)
			fmt.Println("Sin presupuesto suficiente, se omite " + id)
		} else {
			remaining[id] = p.room(context)
		}
	}
	require(len(models) > 0, "Ningún agente dispone de presupuesto suficiente")
	require(d.room(context) != 0, "El orquestador no tiene saldo suficiente. Elige otro o aumenta su límite.")
	direct := len(models) == 1 && len(models[c.Director]) == 1 && len(c.Resumir) == 0
	budget := d.Salida
	if slices.Contains(c.Equipo, c.Director) {
		budget /= 2
	}
	var jobs []Job
	var summary string
	if *demo {
		for _, id := range c.Equipo {
			if models[id] == nil {
				continue
			}
			jobs = append(jobs, Job{id, models[id][0], "Ejemplo para " + goal})
		}
	} else if direct {
		budget = 0
		jobs = []Job{{c.Director, d.Modelos[0], "Resuelve la solicitud completa."}}
	} else {
		plan, e := d.ask(d.Modelos[0], context+"\nSaldo estimado tras reservar contexto por agente (-1 sin tope): "+encode(remaining)+". Reparte el esfuerzo en proporción al saldo. Da tareas breves a quienes tengan menos. Distribuye la tarea entre TODOS estos agentes, una vez cada uno. Elige un modelo permitido por agente "+encode(models)+". "+c.planRequest(), budget)
		check(e)
		summary, e = parsePlan(plan, &jobs)
		check(e)
	}
	require(len(jobs) == len(models), "Plan incompleto")
	for _, j := range jobs {
		require(j.Tarea != "" && slices.Contains(models[j.Agente], j.Modelo), "Asignación inválida "+j.Agente)
		delete(models, j.Agente)
	}
	if !*demo && len(c.Resumir) > 0 {
		if summary != "" {
			c.Memoria = summary
			context = c.conversation(task)
			if *ui {
				fmt.Println(encode(map[string]any{"memoria": summary, "hasta": c.Hasta}))
			}
		} else {
			fmt.Println("Sin resumen válido. Se conserva la memoria anterior y se volverá a intentar.")
			context = "Intercambios anteriores como referencia: " + string(c.Resumir) + "\n" + context
		}
	}
	if *ui && !*demo && !direct && c.Revalidar && slices.Contains(c.Equipo, c.Director) {
		fmt.Println(encode(map[string]string{"revalidar": c.Director}))
		var ok string
		_, err := fmt.Scanln(&ok)
		check(err)
		if ok != "s" {
			zero := 0
			d.Limite = &zero
			c.Proveedores[c.Director] = d
		}
	}
	jobs, e = redistribute(c, context, jobs)
	check(e)
	for _, j := range jobs {
		if *ui {
			fmt.Println(encode(j))
		} else {
			fmt.Printf("%s / %s → %s\n", j.Agente, j.Modelo, strconv.Quote(j.Tarea))
		}
	}
	results := make([]Result, len(jobs))
	errs := make([]error, len(jobs))
	var wg sync.WaitGroup
	for i, j := range jobs {
		wg.Go(func() {
			if *ui {
				defer func() {
					if errs[i] == nil {
						fmt.Println(encode(map[string]string{"agente": j.Agente, "resumen": results[i].Resumen}))
					}
				}()
			}
			if *demo {
				results[i] = Result{"Simulación", map[string]string{"demo-" + j.Agente + ".txt": j.Tarea + "\n"}}
				return
			}
			p := c.Proveedores[j.Agente]
			limit := p.Salida
			if j.Agente == c.Director {
				limit -= budget
			}
			taskPrompt := workPrompt(context, jobs, j)
			if p.Tipo == "agy" && len(p.images) > 0 {
				taskPrompt = strings.TrimSuffix(taskPrompt, "No uses herramientas.")
			}
			answer, e := p.ask(j.Modelo, taskPrompt, limit)
			if e == nil {
				e = decode(answer, &results[i])
			}
			if e != nil {
				errs[i] = fmt.Errorf("%s: %w", j.Agente, e)
			}
		})
	}
	wg.Wait()
	changes := map[string]string{}
	for i, r := range results {
		check(errs[i])
		if !*ui {
			fmt.Println(jobs[i].Agente, strconv.Quote(r.Resumen))
		}
		for name, data := range r.Archivos {
			_, exists := changes[name]
			require(!exists, "Conflicto "+name)
			check(validPath(name))
			changes[name] = data
			if !*ui {
				fmt.Printf("%q → %q\n", name, data)
			}
		}
		if *ui && *webEvents {
			fmt.Println(encode(map[string]any{
				"agente":   jobs[i].Agente,
				"modelo":   jobs[i].Modelo,
				"resumen":  r.Resumen,
				"archivos": r.Archivos,
			}))
		}
	}
	if *apply {
		for name, data := range changes {
			if *ui {
				fmt.Println(encode(map[string]string{"ruta": name, "contenido": data, "antes": original[name]}))
			} else {
				fmt.Printf("¿Guardar %q? [s/N] ", name)
			}
			var yes string
			fmt.Scanln(&yes)
			if yes == "s" {
				check(save(name, data, original))
			}
		}
	}
}
func validPath(name string) error {
	if !filepath.IsLocal(name) || filepath.Clean(name) != name {
		return fmt.Errorf("ruta inválida %q", name)
	}
	for dir := name; dir != "."; dir = filepath.Dir(dir) {
		if strings.HasPrefix(filepath.Base(dir), ".") {
			return fmt.Errorf("ruta oculta %q", dir)
		}
		info, e := os.Lstat(dir)
		if os.IsNotExist(e) {
			continue
		}
		if e != nil {
			return e
		}
		if info.Mode()&os.ModeSymlink != 0 || dir == name && !info.Mode().IsRegular() {
			return fmt.Errorf("ruta no permitida %q", dir)
		}
	}
	return nil
}
func save(name, data string, original map[string]string) error {
	if e := validPath(name); e != nil {
		return e
	}
	dir := filepath.Dir(name)
	if e := os.MkdirAll(dir, 0755); e != nil {
		return e
	}
	tmp, e := os.CreateTemp(dir, ".router-*")
	if e != nil {
		return e
	}
	defer os.Remove(tmp.Name())
	_, e = tmp.WriteString(data)
	closeErr := tmp.Close()
	if e != nil {
		return e
	}
	if closeErr != nil {
		return closeErr
	}
	old, exists := original[name]
	if !exists {
		return os.Link(tmp.Name(), name)
	}
	current, e := os.ReadFile(name)
	if e != nil {
		return e
	}
	if string(current) != old {
		return fmt.Errorf("cambió %s", name)
	}
	info, e := os.Stat(name)
	if e != nil {
		return e
	}
	if e = os.Chmod(tmp.Name(), info.Mode().Perm()); e != nil {
		return e
	}
	return os.Rename(tmp.Name(), name)
}

func workPrompt(context string, jobs []Job, j Job) string {
	return context + "\nPlan " + encode(jobs) + "\nHaz solo tu parte " + encode(j) + ". Devuelve solo JSON {\"resumen\":\"respuesta\",\"archivos\":{\"ruta\":\"contenido completo\"}}. Usa {} en archivos si no hay cambios. Puedes crear archivos nuevos. Solo modifica archivos existentes si fueron aportados. No uses herramientas."
}
