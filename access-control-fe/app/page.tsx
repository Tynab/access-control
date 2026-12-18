"use client";

import { useEffect, useMemo, useState } from "react";
import { ArrowRight, BadgeCheck, Building2, Database, FileSearch, LockKeyhole, ShieldAlert, ShieldCheck, Sparkles, UserRound } from "lucide-react";

import { api, ApiError, type AskResult, type AuthOptions, type Candidate, type User } from "../lib/api";

const MAX_QUESTION_LENGTH = 2000;
const BACKEND_DOWN = "Không kết nối được backend. Hãy chạy API tại cổng 8000.";
const DATABASE_LABELS: Record<string, string> = { postgresql: "PostgreSQL", sqlite: "SQLite" };

function messageFor(error: unknown, fallback: string): string {
  if (error instanceof ApiError && error.status === 0) return BACKEND_DOWN;
  if (error instanceof ApiError && error.status === 429) return "Bạn gửi quá nhiều yêu cầu. Hãy thử lại sau ít phút.";
  if (error instanceof ApiError && error.message) return `${fallback} (${error.message})`;
  return fallback;
}

export default function Home() {
  const [users, setUsers] = useState<User[]>([]);
  const [selected, setSelected] = useState("");
  const [token, setToken] = useState("");
  const [active, setActive] = useState<User | null>(null);
  const [result, setResult] = useState<AskResult | null>(null);
  const [question, setQuestion] = useState("Ngân sách thưởng Finance năm 2026 là bao nhiêu?");
  const [loading, setLoading] = useState(false);
  const [signingIn, setSigningIn] = useState(false);
  const [error, setError] = useState("");
  const [database, setDatabase] = useState("");
  const [options, setOptions] = useState<AuthOptions>({ demo_login: true, password_login: false });
  const [usePassword, setUsePassword] = useState(false);
  const [loginId, setLoginId] = useState("");
  const [password, setPassword] = useState("");

  useEffect(() => {
    api.authOptions()
      .then(found => {
        setOptions(found);
        if (!found.demo_login) {
          setUsePassword(true);
          return;
        }
        return api.users().then(data => { setUsers(data); setSelected(data[0]?.user_id ?? ""); });
      })
      .catch(err => setError(messageFor(err, "Không tải được danh sách demo user.")));
    api.health()
      .then(health => setDatabase(DATABASE_LABELS[health.database] ?? health.database))
      .catch(() => undefined);
  }, []);

  const counts = useMemo(() => ({
    allowed: result?.candidates.filter(c => c.decision === "allowed").length ?? 0,
    // When blocked documents are hidden from this user, denied_count is how many they cannot read.
    denied: result?.denied_count ?? result?.candidates.filter(c => c.decision === "denied").length ?? 0,
  }), [result]);

  async function signIn() {
    if (usePassword && (!loginId.trim() || !password)) return setError("Hãy nhập tài khoản và mật khẩu.");
    if (!usePassword && !selected) return setError("Chưa có demo user để đăng nhập.");
    setError("");
    setSigningIn(true);
    try {
      const data = usePassword ? await api.passwordLogin(loginId.trim(), password) : await api.login(selected);
      setPassword("");
      setToken(data.token);
      setActive(data.user);
      setResult(null);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) setError("Sai tài khoản hoặc mật khẩu.");
      else setError(messageFor(err, usePassword ? "Không thể đăng nhập." : "Không thể đăng nhập demo user."));
    } finally {
      setSigningIn(false);
    }
  }

  async function ask() {
    if (!token) return setError("Chọn demo identity trước khi truy vấn.");
    if (!question.trim()) return setError("Hãy nhập câu hỏi.");
    setLoading(true);
    setError("");
    try {
      setResult(await api.ask(token, question));
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setToken("");
        setActive(null);
        setError("Phiên demo đã hết hạn. Hãy sign in lại.");
      } else {
        setError(messageFor(err, "Truy vấn thất bại. Kiểm tra backend và database."));
      }
    } finally {
      setLoading(false);
    }
  }

  return <main className="min-h-screen bg-slate-950 text-slate-100"><div className="mx-auto max-w-7xl px-5 py-8 lg:px-8">
    <header className="mb-8 flex flex-col justify-between gap-5 border-b border-slate-800 pb-6 md:flex-row md:items-end">
      <div>
        <p className="mb-2 flex items-center gap-2 text-xs font-bold tracking-[.22em] text-teal-300"><ShieldCheck size={15}/> SECURE RAG LAB</p>
        <h1 className="text-3xl font-semibold tracking-tight text-white md:text-5xl">Access Control Lens</h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-slate-400">Quan sát quyền truy cập trước retrieval: chỉ context được phép mới được đưa vào mô hình.</p>
      </div>
      <div className="flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-300"><Database size={15} className="text-teal-300"/> {database ? `${database} audit enabled` : "Audit enabled"}</div>
    </header>

    <section className="grid gap-4 lg:grid-cols-[.9fr_1.1fr]">
      <div className="card">
        <div className="section-title"><UserRound className="text-teal-300" size={18}/><div><p>STEP 01</p><h2>Demo identity</h2></div></div>
        {usePassword ? <>
          <label className="field-label" htmlFor="login-id">Tài khoản</label>
          <input id="login-id" autoComplete="username" value={loginId} onChange={e => setLoginId(e.target.value)}/>
          <label className="field-label" htmlFor="login-password">Mật khẩu</label>
          <input id="login-password" type="password" autoComplete="current-password" value={password}
            onChange={e => setPassword(e.target.value)} onKeyDown={e => { if (e.key === "Enter") void signIn(); }}/>
          <button className="primary" disabled={signingIn} onClick={signIn}><BadgeCheck size={16}/> Sign in <ArrowRight size={16}/></button>
        </> : <>
          <label className="field-label" htmlFor="demo-user">Người dùng</label>
          <select id="demo-user" value={selected} onChange={e => setSelected(e.target.value)}>
            {users.map(user => <option key={user.user_id} value={user.user_id}>{user.display_name} — {user.tenant_id}</option>)}
          </select>
          <button className="primary" disabled={signingIn || !selected} onClick={signIn}><BadgeCheck size={16}/> Sign in demo <ArrowRight size={16}/></button>
        </>}
        {options.demo_login && options.password_login && <button className="example mt-3" onClick={() => { setUsePassword(!usePassword); setError(""); }}>
          {usePassword ? "Dùng demo user" : "Đăng nhập bằng mật khẩu"}
        </button>}
        {active && <div className="mt-4 rounded-xl border border-teal-400/20 bg-teal-400/10 p-4">
          <div className="flex items-center gap-3">
            <div className="grid h-9 w-9 place-items-center rounded-lg bg-teal-300 text-slate-950"><UserRound size={17}/></div>
            <div><strong className="text-sm">{active.display_name}</strong><p className="text-xs text-slate-400">{active.user_id}</p></div>
          </div>
          <div className="mt-3 flex flex-wrap gap-2">{[active.tenant_id, active.department, ...active.roles].map(item => <span className="tag" key={item}>{item}</span>)}</div>
        </div>}
      </div>

      <div className="card">
        <div className="section-title"><FileSearch className="text-cyan-300" size={18}/><div><p>STEP 02</p><h2>Secure retrieval request</h2></div></div>
        <textarea value={question} maxLength={MAX_QUESTION_LENGTH} onChange={e => setQuestion(e.target.value)} aria-label="RAG question"/>
        <div className="mt-3 flex flex-wrap gap-2">
          <button className="example" onClick={() => setQuestion("Khung lương Senior là bao nhiêu?")}>Test restricted HR</button>
          <button className="example" onClick={() => setQuestion("Hệ số thưởng Finance là bao nhiêu?")}>Test Finance</button>
        </div>
        <button className="primary mt-4" disabled={loading} onClick={ask}><Sparkles size={16}/>{loading ? "Đang kiểm tra policy..." : "Retrieve safely"}<ArrowRight size={16}/></button>
      </div>
    </section>

    {error && <div role="alert" className="mt-4 rounded-xl border border-rose-400/30 bg-rose-400/10 px-4 py-3 text-sm text-rose-200">{error}</div>}

    {result && <>
      <section className="mt-5 grid gap-4 md:grid-cols-3">
        <Metric icon={<ShieldCheck size={19}/>} label="Allowed context" value={counts.allowed} color="text-emerald-300"/>
        <Metric icon={<ShieldAlert size={19}/>} label="Blocked candidates" value={counts.denied} color="text-rose-300"/>
        <Metric icon={<Building2 size={19}/>} label="Cited sources" value={result.sources.length} color="text-sky-300"/>
      </section>
      <section className="card mt-5">
        <div className="section-title"><Sparkles className="text-amber-300" size={18}/><div><p>STEP 03</p><h2>Answer from permitted context</h2></div></div>
        <p className="mt-4 text-sm leading-7 text-slate-200">{result.answer}</p>
        <p className="mt-4 text-xs text-slate-400">Sources: <span className="text-teal-300">{result.sources.join(", ") || "none"}</span></p>
      </section>
      <section className="mt-5">
        <div className="mb-3 flex items-center gap-2"><LockKeyhole size={17} className="text-slate-400"/><h2 className="text-lg font-semibold">Retrieval decision map</h2></div>
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">{result.candidates.map(candidate => <CandidateCard candidate={candidate} key={candidate.document_id}/>)}</div>
      </section>
      <section className="card mt-5">
        <div className="section-title"><Database className="text-violet-300" size={18}/><div><p>{database ? `${database.toUpperCase()} AUDIT EVENT` : "AUDIT EVENT"}</p><h2>Decision persisted</h2></div></div>
        <p className="mt-3 text-sm text-slate-300">{new Date(result.audit_event.timestamp).toLocaleString("vi-VN")} · Allowed: {result.audit_event.allowed_document_ids.join(", ") || "none"} · Denied: {result.audit_event.denied_document_ids.join(", ") || "none"}</p>
      </section>
    </>}
  </div></main>;
}

function CandidateCard({ candidate }: { candidate: Candidate }) {
  return <article className={`candidate ${candidate.decision}`}>
    <div className="flex items-start justify-between gap-3">
      <span className="decision">{candidate.decision}</span>
      {candidate.score !== null && <span className="text-xs text-slate-400">score {candidate.score}</span>}
    </div>
    <h3>{candidate.title}</h3>
    <p>{candidate.classification} · {candidate.department}{candidate.page ? ` · trang ${candidate.page}` : ""}</p>
    <code>{candidate.reason}</code>
    {candidate.excerpt && <p className="excerpt">{candidate.excerpt}</p>}
  </article>;
}

function Metric({ icon, label, value, color }: { icon: React.ReactNode; label: string; value: number; color: string }) {
  return <div className="card flex items-center gap-4 py-4"><div className={`rounded-xl bg-slate-800 p-3 ${color}`}>{icon}</div><div><p className="text-xs text-slate-400">{label}</p><strong className="text-2xl text-white">{value}</strong></div></div>;
}
