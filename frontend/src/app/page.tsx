import Link from "next/link";
import { PhoneCall, MessageSquare, ShieldCheck, Layers } from "lucide-react";

export default function HomePage() {
  return (
    <main className="min-h-screen bg-slate-950 text-slate-100">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-6 py-6">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 font-bold text-white">
            AC
          </div>
          <span className="text-xl font-semibold tracking-tight">AI Connect</span>
        </div>
        <div className="flex items-center gap-3">
          <Link
            href="/login"
            className="rounded-lg border border-slate-700 px-4 py-2 text-sm font-medium text-slate-200 hover:bg-slate-900"
          >
            Sign In
          </Link>
          <Link
            href="/register"
            className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500"
          >
            Get Started
          </Link>
        </div>
      </header>

      <section className="mx-auto max-w-5xl px-6 py-16 text-center">
        <span className="inline-flex items-center rounded-full border border-indigo-500/30 bg-indigo-500/10 px-3 py-1 text-xs font-medium text-indigo-300">
          Personal &amp; Business AI Communication SaaS
        </span>
        <h1 className="mt-6 text-4xl font-bold tracking-tight text-white sm:text-5xl">
          Smart AI Voice Calling &amp; WhatsApp Automation in One Unified Brain
        </h1>
        <p className="mx-auto mt-5 max-w-2xl text-base text-slate-400 sm:text-lg">
          Operate separate Personal Assistant and multi-tenant Business workspaces powered by a
          shared multilingual AI engine supporting English, Hindi, Hinglish, and Bhojpuri.
        </p>
        <div className="mt-8 flex flex-wrap justify-center gap-4">
          <Link
            href="/register"
            className="rounded-lg bg-indigo-600 px-6 py-3 text-sm font-semibold text-white hover:bg-indigo-500"
          >
            Create Workspace
          </Link>
          <Link
            href="/dashboard"
            className="rounded-lg border border-slate-700 px-6 py-3 text-sm font-semibold text-slate-200 hover:bg-slate-900"
          >
            Open Dashboard
          </Link>
        </div>
      </section>

      <section className="mx-auto grid max-w-6xl gap-6 px-6 pb-20 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
          <PhoneCall className="h-6 w-6 text-indigo-400" />
          <h2 className="mt-4 font-semibold text-white">AI Voice Calling</h2>
          <p className="mt-2 text-sm text-slate-400">
            Real-time WebSocket audio streaming, explicit AI disclosure, recording consent, and
            human transfer.
          </p>
        </div>
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
          <MessageSquare className="h-6 w-6 text-emerald-400" />
          <h2 className="mt-4 font-semibold text-white">Official WhatsApp API</h2>
          <p className="mt-2 text-sm text-slate-400">
            Meta WhatsApp Cloud API webhooks, approved outbound templates, voice/media AI, and
            human takeover.
          </p>
        </div>
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
          <Layers className="h-6 w-6 text-amber-400" />
          <h2 className="mt-4 font-semibold text-white">Personal &amp; Business Modes</h2>
          <p className="mt-2 text-sm text-slate-400">
            Isolated tenant workspaces, authorized contacts, role-based access control, and shared
            memory.
          </p>
        </div>
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
          <ShieldCheck className="h-6 w-6 text-cyan-400" />
          <h2 className="mt-4 font-semibold text-white">Enterprise Security</h2>
          <p className="mt-2 text-sm text-slate-400">
            Argon2id passwords, JWT rotation &amp; revocation, encrypted credentials, rate limits,
            and audit logs.
          </p>
        </div>
      </section>
    </main>
  );
}
