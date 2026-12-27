package main

import (
	"strings"
	"testing"
)

func TestCommands(t *testing.T) {
	for action, want := range map[string]string{"start": "up --build --detach --wait", "stop": "stop", "check": "config --quiet", "status": "ps --all", "logs": "logs --tail 100"} {
		args, err := composeArgs(action)
		if err != nil || strings.Join(args, " ") != "compose --project-name mechspc-development -f compose.yaml -f tools/launcher/platform.yaml "+want {
			t.Fatal(action, args, err)
		}
	}
	for _, bad := range [][]string{{"down"}, {"stop", "--volumes"}, {"-f"}, {"--version", "start"}} {
		if run(bad) == nil {
			t.Fatal("unexpected command accepted", bad)
		}
	}
}
