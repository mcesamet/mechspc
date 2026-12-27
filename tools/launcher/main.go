// Command mechspc starts the bundled workbench using Docker Compose.
package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
)

var version = "development"
var revision = "local"

const url = "http://127.0.0.1:3810"
const usage = "Usage: mechspc [start|stop|status|logs|check|--version]\nWithout arguments, start the workbench and open the browser."

func composeArgs(action string) ([]string, error) {
	args := []string{"compose", "--project-name", "mechspc-development", "-f", "compose.yaml", "-f", "tools/launcher/platform.yaml"}
	switch action {
	case "start":
		return append(args, "up", "--build", "--detach", "--wait"), nil
	case "stop":
		return append(args, "stop"), nil
	case "status":
		return append(args, "ps", "--all"), nil
	case "logs":
		return append(args, "logs", "--tail", "100"), nil
	case "check":
		return append(args, "config", "--quiet"), nil
	}
	return nil, fmt.Errorf("%s", usage)
}

func openBrowser() error {
	switch runtime.GOOS {
	case "windows":
		return exec.Command("rundll32.exe", "url.dll,FileProtocolHandler", url).Start()
	case "darwin":
		return exec.Command("/usr/bin/open", url).Start()
	default:
		return exec.Command("xdg-open", url).Start()
	}
}

func run(args []string) error {
	action := "start"
	if len(args) > 1 {
		return fmt.Errorf("%s", usage)
	}
	if len(args) == 1 {
		action = args[0]
	}
	switch action {
	case "--help", "-h":
		fmt.Println(usage)
		return nil
	case "--version":
		fmt.Printf("MECHSPC %s (%s) %s/%s\n", version, revision, runtime.GOOS, runtime.GOARCH)
		return nil
	}
	command, err := composeArgs(action)
	if err != nil {
		return err
	}
	exe, err := os.Executable()
	if err != nil {
		return err
	}
	dir := filepath.Join(filepath.Dir(exe), "workbench")
	if _, err := os.Stat(filepath.Join(dir, "compose.yaml")); err != nil {
		return fmt.Errorf("extract the complete archive next to the launcher: %w", err)
	}
	docker, err := exec.LookPath("docker")
	if err != nil {
		return fmt.Errorf("install Docker with Compose v2 and restart your terminal: %w", err)
	}
	cmd := exec.Command(docker, command...)
	cmd.Dir = dir
	cmd.Stdout = os.Stdout
	cmd.Stderr = os.Stderr
	// Keep the displayed URL and the published port consistent on every host.
	for _, kv := range os.Environ() {
		k, _, _ := strings.Cut(kv, "=")
		if !strings.EqualFold(k, "PORT") && !strings.EqualFold(k, "COMPOSE_PROFILES") {
			cmd.Env = append(cmd.Env, kv)
		}
	}
	cmd.Env = append(cmd.Env, "PORT=3810", "COMPOSE_PROFILES=")
	if action == "start" {
		fmt.Println("Starting MECHSPC with Docker. The first build downloads several GB and may take several minutes.")
	}
	if err := cmd.Run(); err != nil {
		return fmt.Errorf("Docker Compose failed (%w). Check the local Docker engine, Linux amd64 support and port 3810", err)
	}
	if action == "start" {
		fmt.Println("Open", url, "in your browser. Run mechspc stop to stop the services.")
		if len(args) == 0 {
			if err := openBrowser(); err != nil {
				fmt.Fprintln(os.Stderr, "Open the address manually.", err)
			}
		}
	}
	return nil
}

func main() {
	if err := run(os.Args[1:]); err != nil {
		fmt.Fprintln(os.Stderr, err)
		if runtime.GOOS == "windows" && len(os.Args) == 1 {
			fmt.Println("Press Enter to exit.")
			fmt.Scanln()
		}
		os.Exit(1)
	}
}
