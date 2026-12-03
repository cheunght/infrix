import { computed, ref } from "vue";

export type ThemeMode = "light" | "dark";

const THEME_STORAGE_KEY = "infrix.theme.v1";

function readInitialTheme(): ThemeMode {
  if (typeof window === "undefined") return "light";
  try {
    const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
    if (saved === "dark" || saved === "light") return saved;
  } catch {
    // Ignore storage read failures.
  }
  return "light";
}

const currentTheme = ref<ThemeMode>(readInitialTheme());

function applyTheme(mode: ThemeMode) {
  if (typeof document === "undefined") return;
  const root = document.documentElement;
  root.classList.toggle("dark", mode === "dark");
  root.style.colorScheme = mode;
}

export function initTheme() {
  applyTheme(currentTheme.value);
}

export function setTheme(mode: ThemeMode) {
  currentTheme.value = mode;
  applyTheme(mode);
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, mode);
  } catch {
    // Ignore storage write failures.
  }
}

export function toggleTheme() {
  setTheme(currentTheme.value === "dark" ? "light" : "dark");
}

export function useTheme() {
  const isDark = computed(() => currentTheme.value === "dark");
  return {
    theme: currentTheme,
    isDark,
    setTheme,
    toggleTheme,
  };
}
