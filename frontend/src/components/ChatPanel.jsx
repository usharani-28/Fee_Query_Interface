import { useCallback, useEffect, useRef, useState } from "react";
import {
  FiBookOpen, FiClock, FiFileText, FiGlobe, FiMessageSquare, FiPlus, FiSend, FiTrash2, FiUser,
} from "react-icons/fi";
import api, { errorMessage, unwrap } from "../services/api";
import { EmptyState, InlineAlert, LoadingState, fmtDateTime, titleCase } from "./ui";

const LANGUAGES = [
  { code: "en", label: "English" },
  { code: "te", label: "తెలుగు" },
  { code: "hi", label: "हिन्दी" },
  { code: "ta", label: "தமிழ்" },
];

const PROVIDER_LABELS = {
  extractive_fallback: "Extractive fallback (no LLM key configured)",
  gemini: "Google Gemini (grounded generation)",
  deterministic: "Deterministic record answer",
  record_template: "Deterministic record answer",
};

function SourceList({ sources }) {
  if (!sources?.length) return null;
  return (
    <div className="fqa-sources mt-2">
      <div className="small fw-semibold text-muted mb-1">Sources</div>
      <div className="d-flex flex-column gap-1">
        {sources.map((s, i) => (
          <div className="fqa-source-item" key={`${s.type}-${s.document_id || i}-${s.chunk_id || i}`}>
            {s.type === "document" ? <FiFileText /> : <FiBookOpen />}
            <div>
              <div className="fw-semibold">{s.label || s.title || "Source"}</div>
              <div className="small text-muted">
                {s.type === "document" ? "Indexed fee document" : "Authorized PostgreSQL records"}
                {s.page ? ` · page ${s.page}` : ""}
                {s.category ? ` · ${titleCase(s.category)}` : ""}
                {s.score !== undefined && s.score !== null ? ` · similarity ${Number(s.score).toFixed(3)}` : ""}
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function MessageBubble({ message }) {
  const isUser = message.role === "user";
  const meta = message.meta || {};
  if (isUser) {
    return (
      <div className="fqa-msg-row user">
        <div className="fqa-msg-avatar"><FiUser /></div>
        <div className="fqa-msg-bubble user">
          <div className="fqa-msg-text">{message.content}</div>
        </div>
      </div>
    );
  }
  const providerKey = meta.provider || "";
  return (
    <div className="fqa-msg-row assistant">
      <div className="fqa-msg-avatar assistant"><FiBookOpen /></div>
      <div className="fqa-msg-bubble assistant">
        <div className="fqa-msg-text">{message.content}</div>
        <SourceList sources={message.sources} />
        <div className="fqa-msg-meta">
          {message.language && <span><FiGlobe /> {titleCase(message.language === "mixed" ? "code-mixed" : message.language)}</span>}
          {providerKey && <span>{PROVIDER_LABELS[providerKey] || titleCase(providerKey)}</span>}
          {meta.grounded === false && <span className="text-warning">Ungrounded / not found</span>}
          {meta.response_time_ms !== undefined && <span><FiClock /> {meta.response_time_ms} ms</span>}
          {meta.records_used && <span className="text-success">Records used</span>}
          {meta.documents_used && <span className="text-success">Documents used</span>}
        </div>
      </div>
    </div>
  );
}

export default function ChatPanel({ role, studentId = null, studentName = "" }) {
  const [sessions, setSessions] = useState([]);
  const [sessionsLoading, setSessionsLoading] = useState(false);
  const [activeId, setActiveId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [loadingSession, setLoadingSession] = useState(false);
  const [suggestions, setSuggestions] = useState([]);
  const [suggestionLang, setSuggestionLang] = useState("en");
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [sourceView, setSourceView] = useState("chat"); // mobile sessions toggle
  const bottomRef = useRef(null);

  const qs = role === "parent" && studentId ? `?student_id=${studentId}` : "";
  const qsAmp = role === "parent" && studentId ? `&student_id=${studentId}` : "";

  const loadSuggestions = useCallback(async () => {
    if (role === "parent" && !studentId) {
      setSuggestions([]);
      return;
    }
    try {
      const res = await api.get(`/api/${role}/chat/suggestions?language=${suggestionLang}${qsAmp}`);
      setSuggestions(unwrap(res)?.suggested_questions || []);
    } catch {
      setSuggestions([]);
    }
  }, [role, studentId, suggestionLang, qsAmp]);

  const loadSessions = useCallback(async () => {
    if (role === "parent" && !studentId) {
      setSessions([]);
      return;
    }
    setSessionsLoading(true);
    try {
      const res = await api.get(`/api/${role}/chat/sessions${qs}`);
      setSessions(unwrap(res)?.sessions || []);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSessionsLoading(false);
    }
  }, [role, studentId, qs]);

  // Reset the conversation only when the selected child / role changes.
  useEffect(() => {
    setActiveId(null);
    setMessages([]);
    setInput("");
    setError("");
    loadSessions();
  }, [role, studentId]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { loadSuggestions(); }, [loadSuggestions]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, sending]);

  const openSession = async (id) => {
    setActiveId(id);
    setSourceView("chat");
    setLoadingSession(true);
    setError("");
    try {
      const res = await api.get(`/api/${role}/chat/sessions/${id}${qs}`);
      const session = unwrap(res)?.session;
      setMessages(session?.messages || []);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoadingSession(false);
    }
  };

  const startNew = () => {
    setActiveId(null);
    setMessages([]);
    setInput("");
    setError("");
    setSourceView("chat");
  };

  const deleteSession = async (id, event) => {
    event?.stopPropagation?.();
    if (!window.confirm("Delete this conversation and its messages?")) return;
    try {
      await api.delete(`/api/${role}/chat/sessions/${id}`);
      if (activeId === id) startNew();
      await loadSessions();
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const sendMessage = async (textOverride) => {
    const text = (textOverride ?? input).trim();
    if (!text || sending) return;
    if (role === "parent" && !studentId) {
      setError("Select a child first.");
      return;
    }
    setError("");
    setInput("");
    setSending(true);
    const optimistic = { id: `tmp-${Date.now()}`, role: "user", content: text };
    setMessages((prev) => [...prev, optimistic]);
    try {
      const body = { message: text };
      if (activeId) body.session_id = activeId;
      if (role === "parent") body.student_id = studentId;
      const res = await api.post(`/api/${role}/chat`, body);
      const data = unwrap(res);
      setActiveId(data.session_id);
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== optimistic.id),
        data.user_message,
        data.assistant_message,
      ]);
      if (data.suggested_questions?.length) setSuggestions(data.suggested_questions);
      loadSessions();
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.id !== optimistic.id));
      setInput(text);
      setError(errorMessage(err));
    } finally {
      setSending(false);
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  if (role === "parent" && !studentId) {
    return (
      <div className="fqa-panel">
        <EmptyState icon={<FiMessageSquare size={24} />} title="Select a child to start chatting" message="The assistant answers only from the selected linked child's records and indexed fee documents." />
      </div>
    );
  }

  return (
    <div className="fqa-chat-shell">
      <aside className={`fqa-chat-sessions ${sourceView === "sessions" ? "d-flex" : "d-none"} d-lg-flex`}>
        <button type="button" className="btn btn-primary w-100 mb-3" onClick={startNew}>
          <FiPlus className="me-2" /> New conversation
        </button>
        <div className="small text-muted text-uppercase fw-semibold mb-2">Recent conversations</div>
        <div className="fqa-session-list flex-grow-1">
          {sessionsLoading && <LoadingState label="Loading conversations..." />}
          {!sessionsLoading && !sessions.length && <p className="small text-muted">No conversations yet.</p>}
          {sessions.map((s) => (
            <div
              key={s.id}
              role="button"
              tabIndex={0}
              className={`fqa-session-item ${activeId === s.id ? "active" : ""}`}
              onClick={() => openSession(s.id)}
              onKeyDown={(e) => { if (e.key === "Enter") openSession(s.id); }}
            >
              <div className="d-flex justify-content-between align-items-start gap-2">
                <div className="min-w-0">
                  <div className="fw-semibold small text-truncate">{s.title}</div>
                  <div className="small text-muted text-truncate">{s.last_message || "No messages yet"}</div>
                  <div className="small text-muted">{fmtDateTime(s.updated_at)} · {s.message_count} msg</div>
                </div>
                <button type="button" className="btn btn-sm btn-link text-danger p-0" title="Delete conversation" aria-label="Delete conversation" onClick={(e) => deleteSession(s.id, e)}>
                  <FiTrash2 />
                </button>
              </div>
            </div>
          ))}
        </div>
      </aside>

      <section className="fqa-chat-main">
        <div className="fqa-chat-head">
          <div>
            <div className="fw-semibold d-flex align-items-center gap-2">
              <FiMessageSquare /> Fee Assistant
              {studentName && <span className="badge text-bg-light border">{studentName}</span>}
            </div>
            <small className="text-muted">Ask about your fees in English, Telugu, Hindi, Tamil or code-mixed phrases.</small>
          </div>
          <button type="button" className="btn btn-sm btn-outline-secondary d-lg-none" onClick={() => setSourceView(sourceView === "chat" ? "sessions" : "chat")}>
            {sourceView === "chat" ? "Sessions" : "Chat"}
          </button>
        </div>

        <div className="fqa-chat-messages">
          {loadingSession ? (
            <LoadingState label="Loading conversation..." />
          ) : !messages.length ? (
            <div className="fqa-chat-welcome">
              <div className="fqa-feature-icon mx-auto"><FiMessageSquare size={22} /></div>
              <h3 className="h5 fw-bold mt-3">How can I help with your fees?</h3>
              <p className="text-muted small">
                Personal dues, payments and deadlines are answered from the selected student's authorized record.
                Policy, scholarship, refund, exam fee and guideline questions are answered from indexed fee documents with sources.
              </p>
              <div className="d-flex flex-wrap justify-content-center gap-2 mt-3">
                {suggestions.map((q) => (
                  <button type="button" key={q} className="fqa-suggestion-chip" onClick={() => sendMessage(q)}>{q}</button>
                ))}
              </div>
            </div>
          ) : (
            <div className="d-flex flex-column gap-3">
              {messages.map((m) => <MessageBubble key={m.id} message={m} />)}
              {sending && (
                <div className="fqa-msg-row assistant">
                  <div className="fqa-msg-avatar assistant"><FiBookOpen /></div>
                  <div className="fqa-msg-bubble assistant">
                    <span className="spinner-border spinner-border-sm me-2" /> Searching your authorized records and indexed fee documents...
                    <div className="small text-muted mt-1">The first request may also wait for the local embedding model to load.</div>
                  </div>
                </div>
              )}
              <div ref={bottomRef} />
            </div>
          )}
        </div>

        {error && <div className="px-3 pt-2"><InlineAlert tone="danger" dismissible onClose={() => setError("")}>{error}</InlineAlert></div>}

        {messages.length > 0 && suggestions.length > 0 && !sending && (
          <div className="fqa-chat-suggestions">
            {suggestions.slice(0, 4).map((q) => (
              <button type="button" key={q} className="fqa-suggestion-chip small" onClick={() => sendMessage(q)}>{q}</button>
            ))}
          </div>
        )}

        <div className="fqa-chat-composer">
          <div className="d-flex align-items-center gap-2 mb-2">
            <label className="small text-muted mb-0" htmlFor="suggestion-lang">Suggestion language</label>
            <select id="suggestion-lang" className="form-select form-select-sm" style={{ width: "auto" }} value={suggestionLang} onChange={(e) => setSuggestionLang(e.target.value)} disabled={sending}>
              {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
            </select>
            <span className="small text-muted ms-auto">Answer language is detected automatically.</span>
          </div>
          <div className="d-flex gap-2 align-items-end">
            <textarea
              className="form-control"
              rows={2}
              maxLength={2000}
              placeholder="Type your fee question… e.g. How much fee is pending?"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              disabled={sending}
              aria-label="Chat message"
            />
            <button type="button" className="btn btn-primary fqa-send-btn" onClick={() => sendMessage()} disabled={sending || !input.trim()}>
              {sending ? <span className="spinner-border spinner-border-sm" /> : <FiSend />}
              <span className="d-none d-sm-inline ms-2">Send</span>
            </button>
          </div>
          <div className="small text-muted mt-2">
            Grounded answers only. If the fee documents do not contain the answer, the assistant says so instead of guessing.
          </div>
        </div>
      </section>
    </div>
  );
}
