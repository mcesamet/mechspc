package main

import (
	"encoding/json"
	"io"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
)

func save(t *testing.T, path string, data []byte) {
	t.Helper()
	if err := os.WriteFile(path, data, 0600); err != nil {
		t.Fatal(err)
	}
}

func fixture(t *testing.T) (string, string) {
	dir := t.TempDir()
	if err := os.Mkdir(filepath.Join(dir, "workbench"), 0700); err != nil {
		t.Fatal(err)
	}
	m := manifest{"mechspc.launcher/1", "candidate", runtime.GOOS + "/" + runtime.GOARCH, make(map[string]string)}
	for _, name := range []string{"workbench/compose.yaml", "SOURCE.txt", "START-HERE.md", "GO-LICENSE.txt"} {
		save(t, filepath.Join(dir, name), []byte(name))
		m.Files[name] = checksum([]byte(name))
	}
	raw, err := json.Marshal(m)
	if err != nil {
		t.Fatal(err)
	}
	save(t, filepath.Join(dir, "MANIFEST.json"), raw)
	return dir, checksum(raw)
}

func TestVerifyInstalledFiles(t *testing.T) {
	for _, kind := range []string{"extra", "missing", "changed", "metadata", "source", "link"} {
		t.Run(kind, func(t *testing.T) {
			dir, pin := fixture(t)
			if err := verifyPackage(dir, pin, "candidate"); err != nil {
				t.Fatal(err)
			}
			path := filepath.Join(dir, "workbench", "compose.yaml")
			switch kind {
			case "extra":
				save(t, filepath.Join(dir, "workbench", ".env"), []byte("extra"))
			case "missing":
				if err := os.Remove(path); err != nil {
					t.Fatal(err)
				}
			case "changed":
				save(t, path, []byte("changed"))
			case "metadata":
				save(t, filepath.Join(dir, "MANIFEST.json"), []byte("{}"))
			case "source":
				save(t, filepath.Join(dir, "SOURCE.txt"), []byte("changed"))
			case "link":
				if err := os.Symlink(path, filepath.Join(dir, "workbench", "alias")); err != nil {
					if runtime.GOOS == "windows" {
						t.Skip("Windows symlink privilege unavailable")
					}
					t.Fatal(err)
				}
			}
			if err := verifyPackage(dir, pin, "candidate"); err == nil {
				t.Fatal("altered installation accepted")
			}
		})
	}
}

func TestPinnedRestore(t *testing.T) {
	dir := t.TempDir()
	data := []byte("test archive")
	save(t, filepath.Join(dir, "database.dump"), data)
	record := backupInfo{"mechspc.postgres/1", strings.Repeat("a", 40), "2026-12-01T00:00:00Z", 17, int64(len(data)), checksum(data), checksum(nil)}
	meta, _ := json.Marshal(record)
	save(t, filepath.Join(dir, "backup.json"), meta)
	valid, err := openBackup(dir, checksum(meta))
	if err != nil {
		t.Fatal(err)
	}
	got, err := io.ReadAll(valid.dump)
	valid.dump.Close()
	if err != nil || string(got) != string(data) {
		t.Fatal("archive not rewound")
	}
	if _, err := openBackup(dir, checksum(nil)); err == nil {
		t.Fatal("untrusted metadata accepted")
	}
	for _, bad := range [][]byte{[]byte("test archivX"), data[:3], append(data, 'x')} {
		save(t, filepath.Join(dir, "database.dump"), bad)
		if _, err := openBackup(dir, checksum(meta)); err == nil {
			t.Fatal("corrupt backup accepted")
		}
	}
	save(t, filepath.Join(dir, "database.dump"), data)
	extra := append([]byte("{\"format\":\"legacy\","), meta[1:]...)
	save(t, filepath.Join(dir, "backup.json"), extra)
	if _, err := openBackup(dir, checksum(extra)); err == nil {
		t.Fatal("duplicate fields accepted")
	}
}

func TestNewFilesAndIsolation(t *testing.T) {
	dir, _ := fixture(t)
	if _, err := outsidePackage(dir, filepath.Join(dir, "workbench", "backup")); err == nil {
		t.Fatal("backup in package")
	}
	dest, err := outsidePackage(dir, filepath.Join(t.TempDir(), "backup.json"))
	if err != nil {
		t.Fatal(err)
	}
	producer := func(w io.Writer) error { _, err := w.Write([]byte("fixture")); return err }
	if err := writeExclusive(dest, producer); err != nil {
		t.Fatal(err)
	}
	if err := writeExclusive(dest, producer); err == nil {
		t.Fatal("existing file overwritten")
	}
	name := "mechspc-recovery-" + strings.Repeat("b", 32)
	if _, err := composeBase("active", ""); err == nil {
		t.Fatal("arbitrary volume selected")
	}
	args, err := composeBase(name, dir)
	if err != nil || args[2] != name || !strings.Contains(strings.Join(args, " "), "recovery.yaml -f compose.access.yaml") {
		t.Fatal(args, err)
	}
	for _, keep := range []bool{true, false} {
		s := strings.Join(recoveryArgs(name, keep), " ")
		if !strings.Contains(s, "--network none") || strings.Contains(s, "--publish") || strings.Contains(s, "--mount") != keep {
			t.Fatal(s)
		}
	}
	for _, argv := range [][]string{{"backup"}, {"restore-copy", "folder"}, {"restore-check", "folder"}, {"verify", "extra"}} {
		if run(argv) == nil {
			t.Fatal(argv)
		}
	}
}
