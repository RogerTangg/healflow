import { PreviewDashboard } from "@/components/preview-dashboard";

export default function Home() {
  return (
    <main className="mx-auto w-full max-w-7xl flex-1 px-6 py-8">
      <header className="mb-6">
        <h1 className="text-2xl font-semibold tracking-tight">HealFlow</h1>
        <p className="text-sm text-muted-foreground">
          Self-healing browser automation · live CDP screencast of the headless browser
        </p>
      </header>
      <PreviewDashboard />
    </main>
  );
}
