import { Link } from "react-router-dom";
import {
  FiArrowRight, FiBarChart2, FiBookOpen, FiCheckCircle, FiFileText, FiGlobe, FiLock,
  FiMessageSquare, FiShield, FiUserCheck, FiUsers,
} from "react-icons/fi";

const FEATURES = [
  {
    icon: FiGlobe,
    title: "Four languages + code-mixing",
    text: "English, Telugu, Hindi and Tamil questions are detected, Unicode-normalized, tokenized and routed to the right intent.",
  },
  {
    icon: FiFileText,
    title: "RAG over fee documents",
    text: "PDF circulars, fee structures, scholarships, refund and payment guidelines are chunked, embedded with bge-m3 and searched in FAISS.",
  },
  {
    icon: FiShield,
    title: "Never invents amounts",
    text: "Personal dues are computed from authorized PostgreSQL records. Policy passages are quoted with page citations, or the assistant says the information was not found.",
  },
  {
    icon: FiUsers,
    title: "Parent accounts with strict ownership",
    text: "Administrators invite or create parents; parents only see linked children and choose one child at a time.",
  },
  {
    icon: FiMessageSquare,
    title: "Conversation history",
    text: "Students and parents can keep sessions, review sources, rename or delete conversations, and see suggested questions.",
  },
  {
    icon: FiBarChart2,
    title: "Fee office analytics",
    text: "Administrators manage categories, fee structures, verified payments, receipts, documents and see real database-backed charts.",
  },
];

export function Landing() {
  return (
    <div className="fqa-public">
      <header className="fqa-public-nav">
        <div className="container d-flex align-items-center justify-content-between gap-3 py-3">
          <Link to="/" className="fqa-auth-brand text-decoration-none">
            <span className="fqa-brand-mark"><FiBookOpen /></span>
            <span><strong>Fee Query Assistant</strong><small className="d-block">Education fee help desk</small></span>
          </Link>
          <nav className="d-flex align-items-center gap-2 gap-md-3">
            <Link to="/about" className="fqa-text-link d-none d-sm-inline">About</Link>
            <Link to="/features" className="fqa-text-link d-none d-sm-inline">Features</Link>
            <Link to="/student/login" className="btn btn-sm btn-primary">Student</Link>
            <Link to="/parent/login" className="btn btn-sm btn-outline-primary">Parent</Link>
            <Link to="/admin/login" className="btn btn-sm btn-outline-dark d-none d-md-inline-flex">Admin</Link>
          </nav>
        </div>
      </header>

      <section className="fqa-hero">
        <div className="container">
          <div className="row align-items-center g-5">
            <div className="col-lg-6">
              <span className="fqa-eyebrow">Grounded multilingual fee assistant</span>
              <h1 className="display-4 fw-bold mt-3 mb-3">
                College fee questions, answered clearly — in your language.
              </h1>
              <p className="lead text-muted mb-4">
                Check pending fees, payment history and deadlines from your own verified record, or ask about
                refunds, scholarships, examination fees and fee-office guidelines from the indexed fee documents.
              </p>
              <div className="d-flex flex-wrap gap-2 mb-4">
                <Link to="/student/login" className="btn btn-primary btn-lg px-4">
                  Student login <FiArrowRight className="ms-1" />
                </Link>
                <Link to="/parent/login" className="btn btn-outline-primary btn-lg px-4">Parent login</Link>
                <Link to="/admin/login" className="btn btn-outline-dark btn-lg px-4">Admin</Link>
              </div>
              <div className="d-flex flex-wrap gap-3 small text-muted">
                <span><FiCheckCircle className="text-success me-1" /> No invented fee amounts</span>
                <span><FiCheckCircle className="text-success me-1" /> Every policy answer cites sources</span>
                <span><FiCheckCircle className="text-success me-1" /> Private student records</span>
              </div>
            </div>
            <div className="col-lg-6">
              <div className="fqa-hero-card">
                <div className="d-flex align-items-center gap-2 mb-3">
                  <span className="fqa-dot" /><span className="fqa-dot" /><span className="fqa-dot" />
                  <small className="text-muted ms-2">Fee Assistant</small>
                </div>
                <div className="fqa-demo-bubble user">How much fee is pending?</div>
                <div className="fqa-demo-bubble bot">
                  <strong>₹40,000.00</strong> outstanding on your record.
                  <div className="small text-muted mt-1">Source: Authorized student fee records (PostgreSQL)</div>
                </div>
                <div className="fqa-demo-bubble user te">Hostel fee details cheppu</div>
                <div className="fqa-demo-bubble bot">
                  Hostel fee: <strong>₹30,000.00</strong> · Paid: ₹15,000.00 · Pending: ₹15,000.00
                  <div className="small text-muted mt-1">Due date: 15 Jan 2027</div>
                </div>
                <div className="fqa-demo-bubble user">What is the refund policy if I withdraw before classes start?</div>
                <div className="fqa-demo-bubble bot">
                  “If a student withdraws before the commencement of classes, 90 percent of the tuition fee paid is refunded…”
                  <div className="small text-muted mt-1">Source: Fee Refund Policy 2026-2027 · page 1</div>
                </div>
                <p className="small text-muted mb-0 mt-3">
                  Illustrative transcript from the seeded fictional demo records.
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="py-5 bg-white">
        <div className="container">
          <div className="text-center mb-5">
            <span className="fqa-eyebrow">Built for students, parents and the fee office</span>
            <h2 className="fw-bold mt-2">What the assistant can do</h2>
          </div>
          <div className="row g-4">
            {FEATURES.map((f) => (
              <div className="col-md-6 col-lg-4" key={f.title}>
                <div className="fqa-feature-card h-100">
                  <div className="fqa-feature-icon"><f.icon size={22} /></div>
                  <h3 className="h6 fw-bold mt-3">{f.title}</h3>
                  <p className="text-muted small mb-0">{f.text}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="py-5">
        <div className="container">
          <div className="fqa-role-strip">
            <div>
              <h2 className="h4 fw-bold mb-1">Choose your workspace</h2>
              <p className="text-muted mb-0 small">Each role has a separate, protected area of the application.</p>
            </div>
            <div className="d-flex flex-wrap gap-2">
              <Link to="/student/login" className="btn btn-primary"><FiUserCheck className="me-2" /> Student</Link>
              <Link to="/parent/login" className="btn btn-outline-primary"><FiUsers className="me-2" /> Parent</Link>
              <Link to="/admin/login" className="btn btn-outline-dark"><FiLock className="me-2" /> Administrator</Link>
            </div>
          </div>
        </div>
      </section>

      <footer className="fqa-public-footer">
        <div className="container d-flex flex-wrap justify-content-between gap-2 py-4">
          <span>Education Fee Query Assistant — academic demonstration project using fictional data.</span>
          <span><Link to="/about" className="fqa-text-link">About</Link> · <Link to="/features" className="fqa-text-link">Features</Link></span>
        </div>
      </footer>
    </div>
  );
}

export function About() {
  return (
    <PublicPage title="About this project" subtitle="An academic RAG and multilingual NLP demonstration, not a real college service.">
      <div className="row g-4">
        <div className="col-lg-8">
          <div className="fqa-panel">
            <h2 className="h5 fw-bold">Purpose</h2>
            <p className="text-muted">
              The Education Fee Query Assistant shows how a fee office can answer repetitive fee questions
              without exposing one student's record to another person. It combines deterministic PostgreSQL
              records for personal dues with retrieval-augmented generation (RAG) over institutional fee PDFs
              for rules, policies, deadlines and circulars.
            </p>
            <h2 className="h5 fw-bold mt-4">How answers are grounded</h2>
            <ul className="text-muted">
              <li><strong>Personal questions</strong> (“How much fee is pending?”, “Show my payment history”) are answered from the signed-in student's own record, or a linked child's record for a parent. No other student's data is loaded.</li>
              <li><strong>Policy questions</strong> (“What is the refund policy?”, “What is the last date to pay the examination fee?”) are routed to FAISS retrieval over processed fee documents. Extracted quotes carry page-level citations.</li>
              <li><strong>Unsupported questions</strong> return an explicit localized “not found” message instead of guessing. When no Gemini API key is configured, the system uses a strictly extractive deterministic fallback.</li>
            </ul>
            <h2 className="h5 fw-bold mt-4">Honest limitations</h2>
            <ul className="text-muted mb-0">
              <li>All names, roll numbers, amounts and PDFs are fictional demonstration data.</li>
              <li>Payments are admin-verified offline fee-office records; no live payment gateway is integrated.</li>
              <li>The offline extractive fallback quotes English source passages; localized template answers are complete for structured personal records. With Gemini configured, free-form generation can answer in the user's language from the same context.</li>
              <li>The demo accounts are generated locally by the seeding command and their credentials are never stored in source control.</li>
            </ul>
          </div>
        </div>
        <div className="col-lg-4">
          <div className="fqa-panel h-100">
            <h2 className="h6 fw-bold text-uppercase text-muted">Technology</h2>
            <ul className="fqa-tech-list list-unstyled mb-0">
              {["React + Vite + Bootstrap 5", "Flask REST API", "PostgreSQL 17 + SQLAlchemy", "FAISS vector index", "BAAI/bge-m3 embeddings (Sentence-Transformers)", "PyMuPDF text extraction", "Optional Google Gemini generation", "pytest test suite + evaluation harness"].map((t) => (
                <li key={t}><FiCheckCircle className="text-success me-2" />{t}</li>
              ))}
            </ul>
            <div className="d-grid gap-2 mt-4">
              <Link to="/student/login" className="btn btn-primary">Open Student workspace</Link>
              <Link to="/parent/login" className="btn btn-outline-primary">Open Parent workspace</Link>
              <Link to="/admin/login" className="btn btn-outline-dark">Open Admin workspace</Link>
            </div>
          </div>
        </div>
      </div>
    </PublicPage>
  );
}

export function Features() {
  const detailed = [
    { role: "Student", icon: FiUserCheck, items: ["Self-register only when roll number and academic details match the administrator roster", "Dashboard with total fee, paid, outstanding, next deadline and category split", "Payment history with downloadable PDF receipts", "Multilingual fee chat with sessions, suggestions and sources", "In-app notifications and profile/password settings"] },
    { role: "Parent", icon: FiUsers, items: ["Login as parent@<ROLL> created directly or through a one-time invitation", "Family dashboard with a child selector; one child viewed at a time", "Fee details, payments and receipts only for linked children", "Chat available for each linked child separately", "No access to any unlinked student's data"] },
    { role: "Administrator", icon: FiShield, items: ["Student roster, student accounts and password resets", "Parent accounts, invitations and parent-child mappings", "Fee categories, fee structures and offline verified payments with receipts", "Pending dues and collection analytics with charts", "PDF document upload, processing, reprocessing, deletion and FAISS index rebuild"] },
  ];
  return (
    <PublicPage title="Features by role" subtitle="One application, three strictly separated workspaces.">
      <div className="row g-4">
        {detailed.map((group) => (
          <div className="col-lg-4" key={group.role}>
            <div className="fqa-panel h-100">
              <div className="fqa-feature-icon"><group.icon size={22} /></div>
              <h2 className="h5 fw-bold mt-3">{group.role}</h2>
              <ul className="text-muted ps-3 mb-0">
                {group.items.map((item) => <li key={item} className="mb-2">{item}</li>)}
              </ul>
            </div>
          </div>
        ))}
      </div>
      <div className="fqa-panel mt-4">
        <h2 className="h5 fw-bold">Multilingual examples</h2>
        <div className="row g-3">
          {[
            ["English", "How much fee is pending?"],
            ["తెలుగు / Code-mixed", "CSE fee entha?"],
            ["हिन्दी", "Total fees kitna hai?"],
            ["தமிழ் / Code-mixed", "Tuition fee evlo?"],
            ["English", "What is the last date to pay the examination fee for the even semester?"],
          ].map(([lang, q]) => (
            <div className="col-md-6" key={q}>
              <div className="fqa-quote-box">
                <div className="small text-muted">{lang}</div>
                <div className="fw-semibold">{q}</div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </PublicPage>
  );
}

export function NotFound() {
  return (
    <div className="fqa-public">
      <div className="container py-5 text-center">
        <div className="fqa-state mx-auto">
          <div className="display-5 fw-bold">404</div>
          <p className="text-muted">This page does not exist or you do not have access to it.</p>
          <Link to="/" className="btn btn-primary">Go to home</Link>
        </div>
      </div>
    </div>
  );
}

function PublicPage({ title, subtitle, children }) {
  return (
    <div className="fqa-public">
      <header className="fqa-public-nav">
        <div className="container d-flex align-items-center justify-content-between gap-3 py-3">
          <Link to="/" className="fqa-auth-brand text-decoration-none">
            <span className="fqa-brand-mark"><FiBookOpen /></span>
            <span><strong>Fee Query Assistant</strong><small className="d-block">Education fee help desk</small></span>
          </Link>
          <nav className="d-flex align-items-center gap-2 gap-md-3">
            <Link to="/about" className="fqa-text-link d-none d-sm-inline">About</Link>
            <Link to="/features" className="fqa-text-link d-none d-sm-inline">Features</Link>
            <Link to="/" className="btn btn-sm btn-outline-primary">Home</Link>
          </nav>
        </div>
      </header>
      <section className="container py-4 py-lg-5">
        <div className="mb-4">
          <h1 className="fw-bold">{title}</h1>
          <p className="text-muted mb-0">{subtitle}</p>
        </div>
        {children}
      </section>
    </div>
  );
}
