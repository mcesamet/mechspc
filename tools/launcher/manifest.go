package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"runtime"
	"strings"
)

var manifestSHA256 string

type manifest struct {
	Format   string            `json:"format"`
	Revision string            `json:"revision"`
	Platform string            `json:"platform"`
	Files    map[string]string `json:"files"`
}

func checksum(b []byte) string {
	sum := sha256.Sum256(b)
	return hex.EncodeToString(sum[:])
}

func fileHash(file io.Reader) (string, int64, error) {
	sum := sha256.New()
	size, err := io.Copy(sum, file)
	return hex.EncodeToString(sum.Sum(nil)), size, err
}

func plainFile(path string) (*os.File, error) {
	info, err := os.Lstat(path)
	if err != nil || !info.Mode().IsRegular() {
		return nil, errors.New("expected a regular file")
	}
	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	opened, err := f.Stat()
	if err != nil || !os.SameFile(info, opened) {
		f.Close()
		return nil, errors.New("file changed while opening")
	}
	return f, nil
}

func pinned(path, expected string) ([]byte, error) {
	f, err := plainFile(path)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	data, err := io.ReadAll(io.LimitReader(f, 1048577))
	if err != nil || len(data) > 1048576 || checksum(data) != expected {
		return nil, errors.New("metadata checksum mismatch")
	}
	return data, nil
}

func verifyPackage(dir, pin, commit string) error {
	data, err := pinned(filepath.Join(dir, "MANIFEST.json"), pin)
	if err != nil {
		return fmt.Errorf("package manifest: %w", err)
	}
	var m manifest
	if json.Unmarshal(data, &m) != nil || m.Format != "mechspc.launcher/1" || m.Revision != commit ||
		m.Platform != runtime.GOOS+"/"+runtime.GOARCH || m.Files["workbench/compose.yaml"] == "" {
		return errors.New("unexpected launcher source or platform")
	}
	verify := func(name string) error {
		expected, ok := m.Files[name]
		if !ok {
			return errors.New("unexpected workbench file")
		}
		f, err := plainFile(filepath.Join(dir, filepath.FromSlash(name)))
		if err != nil {
			return err
		}
		defer f.Close()
		got, _, err := fileHash(f)
		if err != nil || got != expected {
			return fmt.Errorf("packaged bytes changed for %s", name)
		}
		delete(m.Files, name)
		return nil
	}
	for _, name := range []string{"SOURCE.txt", "GO-LICENSE.txt", "START-HERE.md"} {
		if err := verify(name); err != nil {
			return err
		}
	}
	// Walk the actual tree so extra Docker inputs, including .env, cannot go unnoticed.
	err = filepath.WalkDir(filepath.Join(dir, "workbench"), func(path string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if d.Type()&os.ModeSymlink != 0 {
			return errors.New("symbolic link in workbench")
		}
		if d.IsDir() {
			return nil
		}
		name, err := filepath.Rel(dir, path)
		if err != nil {
			return err
		}
		return verify(filepath.ToSlash(name))
	})
	if err != nil {
		return err
	}
	if len(m.Files) != 0 {
		return errors.New("incomplete workbench")
	}
	return nil
}

func outsidePackage(dir, dest string) (string, error) {
	full, err := filepath.Abs(dest)
	if err != nil {
		return "", err
	}
	parent, err := filepath.EvalSymlinks(filepath.Dir(full))
	if err != nil {
		return "", err
	}
	full = filepath.Join(parent, filepath.Base(full))
	base, err := filepath.EvalSymlinks(dir)
	if err != nil {
		return "", err
	}
	if strings.EqualFold(filepath.VolumeName(full), filepath.VolumeName(base)) {
		rel, err := filepath.Rel(base, full)
		if err != nil || filepath.IsLocal(rel) {
			return "", errors.New("keep backups outside the installation")
		}
	}
	return full, nil
}
