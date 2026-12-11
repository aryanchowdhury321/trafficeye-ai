import { create } from 'zustand';

type ThemeMode = 'dark' | 'light';

interface ThemeState {
  theme: ThemeMode;
  toggleTheme: () => void;
  setTheme: (mode: ThemeMode) => void;
}

const THEME_KEY = 'trafficeye_theme';

function applyThemeClass(mode: ThemeMode): void {
  if (typeof document !== 'undefined') {
    document.documentElement.classList.toggle('dark', mode === 'dark');
  }
}

const initialTheme: ThemeMode = (() => {
  try {
    const saved = localStorage.getItem(THEME_KEY);
    const mode: ThemeMode = saved === 'light' ? 'light' : 'dark';
    applyThemeClass(mode);
    return mode;
  } catch {
    applyThemeClass('dark');
    return 'dark';
  }
})();

export const useThemeStore = create<ThemeState>((set) => ({
  theme: initialTheme,
  toggleTheme: () =>
    set((state) => {
      const next: ThemeMode = state.theme === 'dark' ? 'light' : 'dark';
      localStorage.setItem(THEME_KEY, next);
      applyThemeClass(next);
      return { theme: next };
    }),
  setTheme: (mode) => {
    localStorage.setItem(THEME_KEY, mode);
    applyThemeClass(mode);
    set({ theme: mode });
  },
}));
