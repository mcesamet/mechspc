"use client";
import { Moon, Sun } from "lucide-react";
import { useEffect, useState } from "react";

export function Theme() {
  const [dark, setDark] = useState(false);
  useEffect(() => {
    const media = matchMedia("(prefers-color-scheme: dark)");
    function sync() {
      let saved = null;
      try {
        saved = localStorage.getItem("mechspc-theme");
      } catch {}
      const mode = saved === "dark" || (!saved && media.matches);
      document.documentElement.dataset.theme = mode ? "dark" : "light";
      setDark(mode);
    }
    sync();
    media.addEventListener("change", sync);
    window.addEventListener("storage", sync);
    return () => {
      media.removeEventListener("change", sync);
      window.removeEventListener("storage", sync);
    };
  }, []);
  return (
    <button
      className="plain theme"
      title={dark ? "Use light theme" : "Use dark theme"}
      onClick={() => {
        const next = dark ? "light" : "dark";
        document.documentElement.dataset.theme = next;
        setDark(!dark);
        try {
          localStorage.setItem("mechspc-theme", next);
        } catch {}
      }}
    >
      {dark ? <Sun /> : <Moon />}
    </button>
  );
}
