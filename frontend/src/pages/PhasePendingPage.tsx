interface PhasePendingPageProps {
  title: string;
  phase: string;
}

export function PhasePendingPage({ title, phase }: PhasePendingPageProps) {
  return (
    <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-8 text-center space-y-2">
      <h1 className="text-xl font-bold">{title}</h1>
      <p className="text-sm text-slate-500 dark:text-slate-400">
        Route wired in application shell. Full backend integration and interactive UI are scheduled
        in {phase}.
      </p>
    </div>
  );
}
