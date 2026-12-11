import { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Bot,
  CheckCircle2,
  Cpu,
  Download,
  Eye,
  FileSpreadsheet,
  FileText,
  Image as ImageIcon,
  Layers,
  Mic,
  PlayCircle,
  ShieldCheck,
  X,
} from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Feedback';

function downloadTemplate(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

const SAMPLE_MEETING_NOTES = `Q4 Product Launch Sync — Meeting Notes
Attendees: Priya Nair (priya.nair@example.com), Marcus Vance (marcus.vance@example.com)

Decisions & Action Items:
1. Finalize API security review before December 15, 2026 (Owner: Priya Nair).
2. Send launch readiness summary to stakeholders (Owner: Marcus Vance).
3. Prepare onboarding checklist for beta customers — deadline not confirmed yet.
`;

const SAMPLE_DEADLINES_CSV = `Task,Owner,Deadline,Priority,Notes
Finalize API security review,Priya Nair,2026-12-17,Critical,Updated timeline from WhatsApp thread
Send launch readiness summary,Marcus Vance,2026-12-16,High,Requires email approval
Customer onboarding checklist,,Not specified,Medium,Owner missing
`;

export function LandingPage() {
  const [walkthroughOpen, setWalkthroughOpen] = useState(false);

  return (
    <div className="min-h-screen bg-white text-gray-900">
      {/* Header */}
      <header className="border-b border-gray-200 bg-white sticky top-0 z-30">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-md bg-brand-600 text-white flex items-center justify-center font-semibold text-xs">
              CD
            </div>
            <span className="font-semibold text-base tracking-tight">ContextDrop</span>
          </Link>
          <div className="flex items-center gap-3">
            <Link to="/login" className="text-sm font-medium text-gray-600 hover:text-gray-900 px-3 py-1.5">
              Sign in
            </Link>
            <Link to="/register">
              <Button size="md">Get Started</Button>
            </Link>
          </div>
        </div>
      </header>

      {/* Hero */}
      <section className="py-16 sm:py-24 px-4 sm:px-6 border-b border-gray-200 bg-gray-50/40">
        <div className="max-w-4xl mx-auto text-center">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-brand-50 border border-brand-200 text-brand-700 text-xs font-medium mb-6">
            <span>Just Drop It. AI Understands It. Work Gets Done.</span>
          </div>
          <h1 className="text-3xl sm:text-5xl font-semibold tracking-tight text-gray-900 leading-tight">
            Your Information. Automatically Turned Into Action.
          </h1>
          <p className="mt-5 text-base sm:text-lg text-gray-600 max-w-2xl mx-auto leading-relaxed">
            Drop your files. Let AI understand the context, organize your work and execute tasks.
          </p>
          <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
            <Link to="/register">
              <Button size="lg">
                Get Started
                <ArrowRight className="h-4 w-4" />
              </Button>
            </Link>
            <Button variant="outline" size="lg" onClick={() => setWalkthroughOpen(true)}>
              <PlayCircle className="h-4 w-4 text-brand-600" />
              View Demo
            </Button>
          </div>
        </div>

        {/* Product Architecture Preview */}
        <div className="max-w-5xl mx-auto mt-14">
          <div className="bg-white border border-gray-200 rounded-lg shadow-card overflow-hidden">
            <div className="px-4 py-2.5 bg-gray-50 border-b border-gray-200 flex items-center justify-between text-xs text-gray-500">
              <span className="font-medium text-gray-700">ContextDrop Autonomous Pipeline</span>
              <span>UPLOAD → DOCUMENT PROCESSING → OBSERVER → PLANNER → EXECUTOR → HUMAN REVIEW → COMPLETED</span>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 divide-y md:divide-y-0 md:divide-x divide-gray-200">
              <div className="p-5">
                <p className="text-xs font-semibold text-gray-500 uppercase tracking-wider">1. Supported Inputs</p>
                <ul className="mt-3 space-y-2 text-sm text-gray-700">
                  <li className="flex items-center gap-2"><FileText className="h-4 w-4 text-brand-600" /> Meeting PDFs &amp; Text Notes</li>
                  <li className="flex items-center gap-2"><ImageIcon className="h-4 w-4 text-brand-600" /> Screenshots &amp; Handwritten Notes</li>
                  <li className="flex items-center gap-2"><FileSpreadsheet className="h-4 w-4 text-brand-600" /> Excel (.xlsx) &amp; CSV Tables</li>
                  <li className="flex items-center gap-2"><Mic className="h-4 w-4 text-brand-600" /> MP3 &amp; WAV Audio Recordings</li>
                </ul>
              </div>
              <div className="p-5">
                <p className="text-xs font-semibold text-gray-500 uppercase tracking-wider">2. Collaborating Agents</p>
                <div className="mt-3 space-y-2.5 text-sm">
                  <div className="p-2.5 rounded bg-gray-50 border border-gray-200">
                    <span className="font-semibold text-gray-900">Observer Agent</span>
                    <p className="text-xs text-gray-600 mt-0.5">Extracts entities, tasks, deadlines, and exact source references.</p>
                  </div>
                  <div className="p-2.5 rounded bg-gray-50 border border-gray-200">
                    <span className="font-semibold text-gray-900">Planner Agent</span>
                    <p className="text-xs text-gray-600 mt-0.5">Detects cross-file conflicts, scores confidence, classifies risk.</p>
                  </div>
                  <div className="p-2.5 rounded bg-gray-50 border border-gray-200">
                    <span className="font-semibold text-gray-900">Executor Agent</span>
                    <p className="text-xs text-gray-600 mt-0.5">Populates Kanban, drafts emails, queues external approvals.</p>
                  </div>
                </div>
              </div>
              <div className="p-5">
                <p className="text-xs font-semibold text-gray-500 uppercase tracking-wider">3. Controlled Execution</p>
                <ul className="mt-3 space-y-2 text-sm text-gray-700">
                  <li className="flex items-start gap-2">
                    <CheckCircle2 className="h-4 w-4 text-sage-600 mt-0.5 shrink-0" />
                    <span>Live 4-column Action Board backed by PostgreSQL</span>
                  </li>
                  <li className="flex items-start gap-2">
                    <CheckCircle2 className="h-4 w-4 text-sage-600 mt-0.5 shrink-0" />
                    <span>Side-by-side Conflict Resolution with audit history</span>
                  </li>
                  <li className="flex items-start gap-2">
                    <CheckCircle2 className="h-4 w-4 text-sage-600 mt-0.5 shrink-0" />
                    <span>Mandatory Human Approval before Gmail or Calendar writes</span>
                  </li>
                </ul>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Three-Agent Architecture */}
      <section className="py-16 px-4 sm:px-6 max-w-6xl mx-auto">
        <div className="max-w-2xl">
          <h2 className="text-2xl font-semibold tracking-tight text-gray-900">Three-Agent Architecture</h2>
          <p className="mt-2 text-sm text-gray-600">
            Every workspace session runs through three independent modules communicating over a persisted shared JSON state.
          </p>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-5 mt-8">
          <Card className="p-5">
            <div className="h-9 w-9 rounded-md bg-brand-50 border border-brand-200 flex items-center justify-center text-brand-700 mb-4">
              <Eye className="h-4 w-4" />
            </div>
            <h3 className="font-semibold text-base text-gray-900">1. Observer Agent</h3>
            <p className="mt-2 text-sm text-gray-600">
              Parses PDFs, images, spreadsheets, text, and audio. Treats all uploaded files as untrusted data and preserves exact page, row, or line citations.
            </p>
          </Card>
          <Card className="p-5">
            <div className="h-9 w-9 rounded-md bg-brand-50 border border-brand-200 flex items-center justify-center text-brand-700 mb-4">
              <Cpu className="h-4 w-4" />
            </div>
            <h3 className="font-semibold text-base text-gray-900">2. Planner Agent</h3>
            <p className="mt-2 text-sm text-gray-600">
              Synthesizes a 3–5 step execution plan, flags cross-document date contradictions or missing owners, and enforces application-level risk rules.
            </p>
          </Card>
          <Card className="p-5">
            <div className="h-9 w-9 rounded-md bg-sage-50 border border-sage-100 flex items-center justify-center text-sage-700 mb-4">
              <Bot className="h-4 w-4" />
            </div>
            <h3 className="font-semibold text-base text-gray-900">3. Executor Agent</h3>
            <p className="mt-2 text-sm text-gray-600">
              Executes safe internal updates using idempotency keys, prepares Gmail drafts &amp; Calendar previews, and waits for explicit human approval on external actions.
            </p>
          </Card>
        </div>
      </section>

      {/* How It Works + Features */}
      <section className="py-16 px-4 sm:px-6 bg-gray-50/70 border-y border-gray-200">
        <div className="max-w-6xl mx-auto">
          <h2 className="text-2xl font-semibold tracking-tight text-gray-900">How ContextDrop Works</h2>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-5 mt-8">
            {[
              { step: '01', title: 'Drop Multi-Format Files', desc: 'Upload meeting notes, screenshots, spreadsheets, and voice memos into a single workspace session.' },
              { step: '02', title: 'Zero-Prompt Extraction', desc: 'Multimodal processors extract tables, text, images, and audio automatically without writing prompts.' },
              { step: '03', title: 'Resolve Conflicts', desc: 'Review conflicting deadlines or missing assignees side-by-side with source citations.' },
              { step: '04', title: 'Approve & Execute', desc: 'Approve drafted Gmail messages and Google Calendar events with full backend verification.' },
            ].map((item) => (
              <div key={item.step} className="bg-white border border-gray-200 rounded-lg p-5">
                <span className="text-xs font-mono font-semibold text-brand-700">{item.step}</span>
                <h3 className="font-semibold text-sm text-gray-900 mt-2">{item.title}</h3>
                <p className="text-sm text-gray-600 mt-1.5">{item.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Security & Human Approval */}
      <section className="py-16 px-4 sm:px-6 max-w-6xl mx-auto">
        <div className="bg-white border border-gray-200 rounded-lg p-6 sm:p-8 flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
          <div className="max-w-2xl">
            <div className="flex items-center gap-2 text-sage-700 text-xs font-semibold uppercase tracking-wider">
              <ShieldCheck className="h-4 w-4" />
              <span>Security &amp; Human Approval</span>
            </div>
            <h2 className="text-xl font-semibold text-gray-900 mt-2">
              External actions never execute without your explicit approval.
            </h2>
            <p className="text-sm text-gray-600 mt-2">
              Uploaded documents are isolated inside untrusted-data boundaries to prevent prompt injection. High-risk external actions—sending emails or creating calendar events—require backend-verified approval records before Gmail or Google Calendar APIs are called.
            </p>
          </div>
          <div className="flex items-center gap-3 shrink-0">
            <Layers className="h-5 w-5 text-brand-600" />
            <Link to="/register">
              <Button>Create Free Workspace</Button>
            </Link>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-gray-200 py-8 px-4 sm:px-6 bg-white">
        <div className="max-w-6xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-4 text-xs text-gray-500">
          <span>ContextDrop — Autonomous Agentic AI Workspace</span>
          <div className="flex items-center gap-4">
            <Link to="/login" className="hover:text-gray-900">Sign in</Link>
            <Link to="/register" className="hover:text-gray-900">Register</Link>
            <button onClick={() => setWalkthroughOpen(true)} className="hover:text-gray-900">
              Product Walkthrough
            </button>
          </div>
        </div>
      </footer>

      {/* Product Walkthrough Modal (Clearly labeled as Walkthrough + Genuine Sample Files) */}
      {walkthroughOpen && (
        <div className="fixed inset-0 z-50 bg-gray-900/40 flex items-center justify-center p-4">
          <div className="bg-white border border-gray-200 rounded-lg max-w-2xl w-full max-h-[90vh] overflow-y-auto shadow-card">
            <div className="px-5 py-4 border-b border-gray-200 flex items-center justify-between">
              <div>
                <span className="text-[11px] font-semibold uppercase tracking-wider text-brand-700">
                  Interactive Product Walkthrough
                </span>
                <h3 className="text-base font-semibold text-gray-900">
                  How ContextDrop Processes Real Multi-File Inputs
                </h3>
              </div>
              <button
                onClick={() => setWalkthroughOpen(false)}
                className="p-1 text-gray-400 hover:text-gray-700"
                aria-label="Close walkthrough"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="p-5 space-y-5 text-sm text-gray-700">
              <p className="text-gray-600">
                This walkthrough explains the live pipeline without simulated AI results. Download the genuine example files below, sign in, and drop them into a real workspace to observe actual Observer, Planner, and Executor output.
              </p>

              <div className="space-y-3">
                <div className="p-3.5 rounded-md border border-gray-200 bg-gray-50">
                  <p className="font-semibold text-gray-900">Step 1: Drop Related Files</p>
                  <p className="text-xs text-gray-600 mt-1">
                    Notice the two sample files below contain an intentional deadline contradiction (December 15 vs. 2026-12-17) and a missing owner row.
                  </p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => downloadTemplate('meeting_notes_sample.txt', SAMPLE_MEETING_NOTES, 'text/plain')}
                    >
                      <Download className="h-3.5 w-3.5" />
                      Download meeting_notes_sample.txt
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => downloadTemplate('deadlines_sample.csv', SAMPLE_DEADLINES_CSV, 'text/csv')}
                    >
                      <Download className="h-3.5 w-3.5" />
                      Download deadlines_sample.csv
                    </Button>
                  </div>
                </div>

                <div className="p-3.5 rounded-md border border-gray-200">
                  <p className="font-semibold text-gray-900">Step 2: Observer → Planner → Executor</p>
                  <p className="text-xs text-gray-600 mt-1">
                    Observer extracts text, emails, and dates with file/line citations. Planner detects the December 15 vs. December 17 mismatch and flags the missing owner without guessing. Executor writes tasks to the Kanban board and stages Approval Center requests for Gmail &amp; Calendar.
                  </p>
                </div>

                <div className="p-3.5 rounded-md border border-gray-200">
                  <p className="font-semibold text-gray-900">Step 3: Human Review &amp; Real Execution</p>
                  <p className="text-xs text-gray-600 mt-1">
                    Resolve conflicts in the Conflict Center, approve external actions in the Approval Center, and track every API call in Execution History.
                  </p>
                </div>
              </div>

              <div className="flex justify-end gap-2 pt-2 border-t border-gray-200">
                <Button variant="outline" onClick={() => setWalkthroughOpen(false)}>
                  Close
                </Button>
                <Link to="/register" onClick={() => setWalkthroughOpen(false)}>
                  <Button>Start Real Workspace</Button>
                </Link>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
