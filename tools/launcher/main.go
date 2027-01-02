// Command mechspc starts the bundled workbench using Docker Compose.
package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"runtime"
	"strings"
)

var version = "development"
var revision = "local"

const url = "http://127.0.0.1:3810"
const usage = `Usage: mechspc [start|stop|status|logs|check|verify|--version]
       mechspc backup NEW_DIRECTORY
       mechspc verify-backup|restore-check|restore-copy DIRECTORY MANIFEST_SHA256
Without arguments, start the workbench and open the browser.`

var restored = regexp.MustCompile("^mechspc-recovery-[a-f0-9]{32}$")

func composeBase(volume, access string) ([]string, error) {
	args := []string{"compose", "--project-name", "mechspc-development", "-f", "compose.yaml", "-f", "tools/launcher/platform.yaml"}
	if volume != "" {
		if !restored.MatchString(volume) {
			return nil, fmt.Errorf("invalid recovery volume")
		}
		args[2] = volume
		args = append(args, "-f", "tools/launcher/recovery.yaml")
	}
	if access != "" {
		if !filepath.IsAbs(access) {
			return nil, fmt.Errorf("MECHSPC_ACCESS_DIR must be absolute")
		}
		args = append(args, "-f", "compose.access.yaml")
	}
	return args, nil
}

func composeArgs(action string) ([]string, error) {
	if _, set := os.LookupEnv("MECHSPC_ACCESS_FILE"); set {
		return nil, fmt.Errorf("select MECHSPC_ACCESS_DIR for Compose instead of MECHSPC_ACCESS_FILE")
	}
	if val, set := os.LookupEnv("MECHSPC_ACCESS_DIR"); set && val == "" {
		return nil, fmt.Errorf("empty MECHSPC_ACCESS_DIR")
	}
	args, err := composeBase(os.Getenv("MECHSPC_RESTORED_VOLUME"), os.Getenv("MECHSPC_ACCESS_DIR"))
	if err != nil {
		return nil, err
	}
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
	case "backup":
		return append(args, "exec", "-T", "db"), nil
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

type dockerCLI struct{ exe, dir string }

func (d dockerCLI) cmd(args ...string) *exec.Cmd {
	cmd := exec.Command(d.exe, args...)
	cmd.Dir = d.dir
	for _, kv := range os.Environ() {
		k, _, _ := strings.Cut(kv, "=")
		switch strings.ToUpper(k) {
		case "PORT", "COMPOSE_PROFILES", "COMPOSE_ENV_FILES", "COMPOSE_DISABLE_ENV_FILE", "POSTGRES_PASSWORD":
		default:
			cmd.Env = append(cmd.Env, kv)
		}
	}
	cmd.Env = append(cmd.Env, "PORT=3810", "COMPOSE_PROFILES=", "COMPOSE_DISABLE_ENV_FILE=1")
	return cmd
}

func run(args []string) error {
	action := "start"
	if len(args) > 0 {
		action = args[0]
	}
	want := 1
	switch action {
	case "backup":
		want = 2
	case "verify-backup", "restore-check", "restore-copy":
		want = 3
	}
	if len(args) > 0 && len(args) != want {
		return fmt.Errorf("%s", usage)
	}
	switch action {
	case "--help", "-h":
		fmt.Println(usage)
		return nil
	case "--version":
		fmt.Printf("MECHSPC %s (%s) %s/%s\n", version, revision, runtime.GOOS, runtime.GOARCH)
		return nil
	case "start", "check", "stop", "status", "logs", "verify", "backup", "verify-backup", "restore-check", "restore-copy":
	default:
		return fmt.Errorf("%s", usage)
	}
	exe, err := os.Executable()
	if err != nil {
		return err
	}
	dir := filepath.Dir(exe)
	if err := verifyPackage(dir, manifestSHA256, revision); err != nil {
		return fmt.Errorf("verify a fresh, complete extraction: %w", err)
	}
	if action == "verify" {
		fmt.Println("Verified workbench", revision, manifestSHA256)
		return nil
	}
	if action == "verify-backup" {
		b, err := openBackup(args[1], args[2])
		if err != nil {
			return err
		}
		defer b.dump.Close()
		fmt.Println("Verified backup", b.info.Revision, b.info.DumpBytes)
		return nil
	}
	docker, err := exec.LookPath("docker")
	if err != nil {
		return fmt.Errorf("install Docker with Compose v2 and restart your terminal: %w", err)
	}
	cli := dockerCLI{docker, filepath.Join(dir, "workbench")}
	if action == "restore-check" || action == "restore-copy" {
		return cli.restore(args[1], args[2], action == "restore-copy")
	}
	command, err := composeArgs(action)
	if err != nil {
		return err
	}
	if action == "backup" {
		destination, err := outsidePackage(dir, args[1])
		if err != nil {
			return err
		}
		return cli.backup(command, destination)
	}
	cmd := cli.cmd(command...)
	cmd.Stdout = os.Stdout
	cmd.Stderr = os.Stderr
	if action == "start" {
		fmt.Println("Starting MECHSPC with Docker. The first build downloads several GB and may take several minutes.")
	}
	if err := cmd.Run(); err != nil {
		return fmt.Errorf("Docker Compose failed (%w). Check the local Docker engine, Linux amd64 support and port 3810", err)
	}
	if action == "start" {
		fmt.Println("Open", url, "in your browser. Run mechspc stop to stop the services.")
		if len(args) == 0 {
			return openBrowser()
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
